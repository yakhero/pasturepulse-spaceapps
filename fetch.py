"""Download NASA data for each pasture and cache it in data/.

Sources (no login needed):
  - NASA POWER daily point API: air temperature (T2M) and relative humidity (RH2M)
  - ORNL DAAC MODIS web service: MOD13Q1 NDVI and pixel reliability (250 m, 16-day)

Usage:  python fetch.py                 (all sites)
        python fetch.py upper_a         (one site)
        python fetch.py --power-only    (weather only, about 1 minute; NDVI and snow come from
                                         Google Earth Engine via import_ee.py)
Safe to re-run: it only downloads what is missing.
"""

import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import config

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
MODIS_URL = "https://modis.ornl.gov/rst/api/v1/MOD13Q1"
HEADERS = {"Accept": "application/json"}
NDVI_BAND = "250m_16_days_NDVI"
REL_BAND = "250m_16_days_pixel_reliability"


def _get(url, params, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=90)
            if r.status_code == 200:
                return r.json()
            print(f"  HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code in (400, 404, 422):
                return None
        except requests.RequestException as e:
            print(f"  network error: {e}")
        time.sleep(3 * (i + 1))
    return None


# ---------------- NASA POWER ----------------
def fetch_power(p):
    out = DATA / f"{p['id']}_weather.csv"
    end = date.today() - timedelta(days=1)
    params = {
        "parameters": "T2M,RH2M",
        "community": "AG",
        "longitude": p["lon"],
        "latitude": p["lat"],
        "start": f"{config.FIRST_YEAR}0101",
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
    }
    print(f"[POWER] {p['id']}: {params['start']} to {params['end']}")
    js = _get(POWER_URL, params)
    if js is None:
        print("  POWER request failed; nothing saved.")
        return
    fill = js.get("header", {}).get("fill_value", -999)
    par = js["properties"]["parameter"]
    df = pd.DataFrame({"t2m": par["T2M"], "rh2m": par["RH2M"]})
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df = df.replace(fill, np.nan).astype(float)
    df.index.name = "date"
    coords = js.get("geometry", {}).get("coordinates", [None, None, None])
    grid_elev = coords[2] if len(coords) > 2 else None
    df.to_csv(out)
    (DATA / f"{p['id']}_power_meta.json").write_text(
        json.dumps({"grid_elevation_m": grid_elev, "fetched": str(date.today())})
    )
    print(f"  saved {len(df)} days (grid elevation {grid_elev} m)")


# ---------------- MODIS (ORNL) ----------------
def _modis_dates(p):
    js = _get(f"{MODIS_URL}/dates", {"latitude": p["lat"], "longitude": p["lon"]})
    if not js:
        return []
    ds = [d["modis_date"] for d in js.get("dates", [])]
    return [d for d in ds if config.FIRST_YEAR <= int(d[1:5])]


def _modis_band(p, band, d0, d1):
    params = {
        "latitude": p["lat"],
        "longitude": p["lon"],
        "band": band,
        "startDate": d0,
        "endDate": d1,
        "kmAboveBelow": 1,
        "kmLeftRight": 1,
    }
    js = _get(f"{MODIS_URL}/subset", params)
    if not js:
        return {}
    return {s["modis_date"]: s["data"] for s in js.get("subset", []) if s.get("band") == band}


def fetch_modis(p):
    out = DATA / f"{p['id']}_modis.csv"
    done = set()
    rows = []
    if out.exists():
        old = pd.read_csv(out)
        rows = old.to_dict("records")
        done = set(old["modis_date"])
    dates = _modis_dates(p)
    todo = [d for d in dates if d not in done]
    print(f"[MODIS] {p['id']}: {len(dates)} composites, {len(todo)} to download")
    for i in range(0, len(todo), 10):  # service limit: 10 dates per request
        chunk = todo[i : i + 10]
        ndvi = _modis_band(p, NDVI_BAND, chunk[0], chunk[-1])
        rel = _modis_band(p, REL_BAND, chunk[0], chunk[-1])
        for d in chunk:
            if d not in ndvi or d not in rel:
                continue
            nv = np.array(ndvi[d], dtype=float)
            rv = np.array(rel[d], dtype=float)
            good = (rv <= 1) & (rv >= 0) & (nv > -2000)
            valid = (rv >= 0) & (rv <= 3)
            rows.append(
                {
                    "modis_date": d,
                    "date": (datetime(int(d[1:5]), 1, 1) + timedelta(days=int(d[5:]) - 1)).date().isoformat(),
                    "ndvi": float(np.median(nv[good]) * 0.0001) if good.sum() >= 5 else np.nan,
                    "good_pixels": int(good.sum()),
                    "snow_fraction": float((rv[valid] == 2).mean()) if valid.sum() else np.nan,
                    "cloud_fraction": float((rv[valid] == 3).mean()) if valid.sum() else np.nan,
                }
            )
        pd.DataFrame(rows).sort_values("date").to_csv(out, index=False)
        print(f"  {min(i + 10, len(todo))}/{len(todo)}")
        time.sleep(0.3)
    print(f"  saved {out.name}")


if __name__ == "__main__":
    args = sys.argv[1:]
    power_only = "--power-only" in args
    sites = config.PASTURES + config.CONTROLS
    ids = [a for a in args if not a.startswith("--")] or [p["id"] for p in sites]
    for p in sites:
        if p["id"] in ids:
            fetch_power(p)
            if not power_only:
                fetch_modis(p)
