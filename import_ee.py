"""Convert the Google Earth Engine exports into the files PasturePulse reads.

Inputs (download from Google Drive after running earthengine/sites_v2.js):
  data/ee_v2_ndvi.csv  -> data/<id>_modis.csv   (16-day MOD13Q1 NDVI, snow and cloud share per box)
  data/ee_v2_snow.csv  -> data/mod10a1_snow.csv (daily MOD10A1 snow share per box)

NDVI is the median of good-quality pixels (SummaryQA 0-1) in the ~2 km box; a composite with
fewer than 25% good pixels is left empty. Usage: python import_ee.py
"""
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
MIN_GOOD_SHARE = 0.25

nd = pd.read_csv(DATA / "ee_v2_ndvi.csv", parse_dates=["date"])
for pid, g in nd.groupby("id"):
    g = g.sort_values("date")
    out = pd.DataFrame({
        "modis_date": [f"A{d.year}{d.dayofyear:03d}" for d in g["date"]],
        "date": g["date"].dt.date.astype(str),
        "ndvi": np.where(g["good_share_mean"] >= MIN_GOOD_SHARE, g["ndvi_median"], np.nan),
        "ndvi_mean": np.where(g["good_share_mean"] >= MIN_GOOD_SHARE, g["ndvi_mean"], np.nan),
        "good_share": g["good_share_mean"].round(3),
        "snow_fraction": g["snow_fraction_mean"].round(3),
        "cloud_fraction": g["cloud_fraction_mean"].round(3),
    })
    out.to_csv(DATA / f"{pid}_modis.csv", index=False)
    print(f"{pid}_modis.csv: {len(out)} composites, {out['ndvi'].isna().sum()} empty")

sn = pd.read_csv(DATA / "ee_v2_snow.csv")
sn[["id", "date", "valid", "snow"]].to_csv(DATA / "mod10a1_snow.csv", index=False)
print(f"mod10a1_snow.csv: {len(sn)} rows")
