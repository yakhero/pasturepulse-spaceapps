"""Transparent rules. Every alert and every strategy metric is decided here.

No machine learning and no LLM decides anything. Evidence for a given date or
year uses only data from earlier years (no look-ahead).
"""

from dataclasses import dataclass, field
from math import erf, exp, sqrt

import numpy as np
import pandas as pd

import config
from config import src, val


# ---------------- formulas ----------------
def thi(ta_c, rh_pct):
    """Yak THI, Krishnan et al. 2009: 0.8*Ta + (RH/100)*(Ta-14.3) + 46.4."""
    return 0.8 * ta_c + (rh_pct / 100.0) * (ta_c - 14.3) + 46.4


def vci(ndvi_now, ndvi_min, ndvi_max):
    if ndvi_max is None or ndvi_min is None or ndvi_max - ndvi_min <= 1e-6:
        return np.nan
    return 100.0 * (ndvi_now - ndvi_min) / (ndvi_max - ndvi_min)


def _es(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def correct_to_pasture(t_grid, rh_grid, grid_elev, pasture_elev):
    """Lapse-rate temperature correction; humidity re-derived by holding vapour pressure fixed."""
    if grid_elev is None or pd.isna(grid_elev):
        return t_grid, rh_grid
    t_p = t_grid + val("lapse_rate_c_per_km") * (pasture_elev - grid_elev) / 1000.0
    e = rh_grid / 100.0 * _es(t_grid)
    rh_p = np.minimum(100.0, 100.0 * e / _es(t_p))
    return t_p, rh_p


def sen_slope_mk(years, values):
    """Sen's slope (units per year) and Mann-Kendall two-sided p-value."""
    x = np.asarray(years, float)
    y = np.asarray(values, float)
    ok = ~np.isnan(y)
    x, y = x[ok], y[ok]
    n = len(y)
    if n < 8:
        return np.nan, np.nan, n
    slopes = [(y[j] - y[i]) / (x[j] - x[i]) for i in range(n) for j in range(i + 1, n) if x[j] != x[i]]
    s = sum(np.sign(y[j] - y[i]) for i in range(n) for j in range(i + 1, n))
    var = n * (n - 1) * (2 * n + 5) / 18.0
    z = 0 if s == 0 else (s - np.sign(s)) / sqrt(var)
    p = 2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2))))
    return float(np.median(slopes)), float(p), n


# ---------------- data prep ----------------
def prepare_weather(df, grid_elev, pasture_elev):
    df = df.copy()
    t, rh = correct_to_pasture(df["t2m"], df["rh2m"], grid_elev, pasture_elev)
    df["t_pasture"], df["rh_pasture"] = t, rh
    df["thi"] = thi(df["t_pasture"], df["rh_pasture"])
    df["thi_uncorrected"] = thi(df["t2m"], df["rh2m"])
    df["year"] = df.index.year
    df["doy"] = df.index.dayofyear
    return df


def prepare_modis(df):
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["year"] = df["date"].dt.year
    df["doy"] = df["date"].dt.dayofyear
    return df.sort_values("date").reset_index(drop=True)


# ---------------- signals ----------------
@dataclass
class Signal:
    name: str
    level: str  # GREEN / AMBER / RED / NO DATA / OFF SEASON
    reason: str
    cause: str = ""
    inputs: dict = field(default_factory=dict)
    thresholds: list = field(default_factory=list)  # (name, value, source)


def heat_signal(w, as_of):
    th = [
        ("THI limit", val("thi_limit"), src("thi_limit")),
        ("Consecutive days for Amber", val("heat_amber_days"), src("heat_amber_days")),
        ("Red percentile", val("heat_red_percentile"), src("heat_red_percentile")),
    ]
    as_of = pd.Timestamp(as_of)
    recent = w[w.index <= as_of].tail(int(val("heat_amber_days")))
    if recent.empty or (as_of - recent.index[-1]).days > val("stale_weather_days") or recent["thi"].isna().any():
        return Signal("Heat", "NO DATA", "Weather data missing or older than allowed", thresholds=th)
    today = float(recent["thi"].iloc[-1])
    inputs = {
        "date": str(recent.index[-1].date()),
        "air temp at pasture (C)": round(float(recent["t_pasture"].iloc[-1]), 1),
        "humidity at pasture (%)": round(float(recent["rh_pasture"].iloc[-1]), 1),
        "THI today": round(today, 2),
        "THI uncorrected": round(float(recent["thi_uncorrected"].iloc[-1]), 2),
    }
    if not (recent["thi"] > val("thi_limit")).all() or len(recent) < val("heat_amber_days"):
        return Signal("Heat", "GREEN", f"THI not above {val('thi_limit')} for {val('heat_amber_days')} days in a row", inputs=inputs, thresholds=th)
    hist = w[(w["year"] < as_of.year)]
    if hist["year"].nunique() < val("min_baseline_years"):
        return Signal("Heat", "AMBER", "Above the yak limit; too few past years to tell if this is unusual", inputs=inputs, thresholds=th)
    pcts = []
    for d in recent.index:
        diff = np.minimum(abs(hist["doy"] - d.dayofyear), 365 - abs(hist["doy"] - d.dayofyear))
        pcts.append(float(np.percentile(hist.loc[diff <= val("heat_window_days"), "thi"].dropna(), val("heat_red_percentile"))))
    inputs["past-years 90th percentile THI (today)"] = round(pcts[-1], 2)
    if all(float(t) >= p for t, p in zip(recent["thi"], pcts)):
        return Signal("Heat", "RED", "Unusually hot: in the hottest 10% for this time of year for 3 days in a row", inputs=inputs, thresholds=th)
    return Signal("Heat", "AMBER", "Above the yak limit, as on most summer days at this elevation (seasonal, no alert)", inputs=inputs, thresholds=th)


def _latest_composite(m, as_of):
    as_of = pd.Timestamp(as_of)
    sub = m[m["date"] <= as_of]
    if sub.empty or (as_of - sub["date"].iloc[-1]).days > val("stale_ndvi_days"):
        return None, None
    return sub.iloc[-1], (sub.iloc[-2] if len(sub) > 1 else None)


def forage_signal(m, as_of):
    th = [
        ("VCI Green from", val("vci_green"), src("vci_green")),
        ("VCI Amber from", val("vci_amber"), src("vci_amber")),
        ("Min baseline years", val("min_baseline_years"), src("min_baseline_years")),
    ]
    now, _ = _latest_composite(m, as_of)
    if now is None or pd.isna(now["ndvi"]):
        return Signal("Forage", "NO DATA", "No recent cloud-free MODIS composite", thresholds=th)
    base = m[(m["year"] < now["year"]) & (m["doy"] == now["doy"])]["ndvi"].dropna()
    if len(base) < val("min_baseline_years"):
        return Signal("Forage", "NO DATA", "Too few past years for this composite", thresholds=th)
    v = vci(now["ndvi"], base.min(), base.max())
    inputs = {"composite": str(now["date"].date()), "NDVI": round(now["ndvi"], 3), "past min": round(base.min(), 3), "past max": round(base.max(), 3), "VCI": round(v, 1), "baseline years": len(base)}
    if v >= val("vci_green"):
        lvl = "GREEN"
    elif v >= val("vci_amber"):
        lvl = "AMBER"
    else:
        lvl = "RED"
    return Signal("Forage", lvl, f"VCI {v:.0f} against {len(base)} past years", inputs=inputs, thresholds=th)


def season_curve(m, before_year):
    hist = m[m["year"] < before_year]
    curve = hist.groupby("doy")["ndvi"].mean().dropna()
    season = curve[(curve.index >= val("season_start_doy")) & (curve.index <= val("season_end_doy"))]
    peaks = []
    for y, g in hist.groupby("year"):
        g = g[(g["doy"] >= val("season_start_doy")) & (g["doy"] <= val("season_end_doy"))].dropna(subset=["ndvi"])
        if len(g) >= 5:
            peaks.append(int(g.loc[g["ndvi"].idxmax(), "doy"]))
    return season, peaks


def migration_signal(m, as_of):
    th = [
        ("Snow fraction for snow-free", val("snow_free_fraction"), src("snow_free_fraction")),
        ("Green-up share of seasonal range", val("greenup_fraction"), src("greenup_fraction")),
    ]
    as_of = pd.Timestamp(as_of)
    doy = as_of.dayofyear
    if doy < val("season_start_doy") or doy > val("season_end_doy"):
        return Signal("Migration", "OFF SEASON", "Outside the grazing season", thresholds=th)
    now, prev = _latest_composite(m, as_of)
    if now is None or prev is None or pd.isna(now["snow_fraction"]):
        return Signal("Migration", "NO DATA", "No recent MODIS composite", thresholds=th)
    curve, peaks = season_curve(m, as_of.year)
    if len(peaks) < val("min_baseline_years") or curve.empty:
        return Signal("Migration", "NO DATA", "Too few past years", thresholds=th)
    smin, smax = curve.min(), curve.max()
    target = smin + val("greenup_fraction") * (smax - smin)
    peak_doy = float(np.median(peaks))
    rising = pd.notna(now["ndvi"]) and pd.notna(prev["ndvi"]) and now["ndvi"] > prev["ndvi"]
    snow_ok = now["snow_fraction"] < val("snow_free_fraction")
    green_ok = pd.notna(now["ndvi"]) and now["ndvi"] >= target
    inputs = {"composite": str(now["date"].date()), "snow fraction": round(now["snow_fraction"], 2), "NDVI": None if pd.isna(now["ndvi"]) else round(now["ndvi"], 3), "previous NDVI": None if pd.isna(prev["ndvi"]) else round(prev["ndvi"], 3), "green-up target NDVI": round(target, 3), "usual peak (day of year)": int(peak_doy)}
    if doy > peak_doy and pd.notna(now["ndvi"]) and pd.notna(prev["ndvi"]) and now["ndvi"] < prev["ndvi"]:
        return Signal("Migration", "RED", "Past the usual peak and greenness is falling", cause="past_peak", inputs=inputs, thresholds=th)
    if snow_ok and rising and green_ok:
        return Signal("Migration", "GREEN", "Snow-free, greening and above green-up target", cause="ready", inputs=inputs, thresholds=th)
    cause = "snow" if not snow_ok else "grass"
    why = "Still snow on the pasture" if cause == "snow" else "Snow has gone but grass is not growing enough yet"
    return Signal("Migration", "AMBER", why, cause=cause, inputs=inputs, thresholds=th)



# ---------------- daily snow (MOD10A1, via Earth Engine) ----------------
def prepare_snow(df):
    """Daily snow fraction per pasture from the Earth Engine export (columns id, date, valid, snow)."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["frac"] = df["snow"] / df["valid"].where(df["valid"] >= val("snow_min_valid"))
    return {pid: g.set_index("date")["frac"].asfreq("D") for pid, g in df.groupby("id")}


def daily_snow_off(frac, year):
    """First day (from 1 March) when smoothed daily snow fraction drops below the snow-free
    threshold and stays there for `snow_hold_days` days. None if not found or too little data."""
    g = frac[str(year)]
    if g.notna().sum() < 100:
        return None
    sm = g.interpolate(limit=20).rolling(15, center=True, min_periods=5).median()
    sm = sm[(sm.index.dayofyear >= 60) & (sm.index.dayofyear <= 250)]
    hold = int(val("snow_hold_days"))
    run = (sm < val("snow_free_fraction")).astype(int).rolling(hold).sum().shift(-(hold - 1))
    hit = run[run == hold]
    return int(hit.index[0].dayofyear) if len(hit) else None


def summer_ndvi(m):
    return float(m[m["date"].dt.month.isin([6, 7, 8])]["ndvi"].mean())


def is_pasture(m):
    """Calibration rule: a site counts as grazing land only if its June-August mean NDVI clears the bar."""
    return summer_ndvi(m) >= val("pasture_min_summer_ndvi")


def calibration_table(modis, snow=None):
    """Known-answer checks: does the satellite see what we know is on the ground?"""
    expect = {
        "lower": ("Village fields, 3,174 m", "Little snow after March; green in summer (irrigated)"),
        "upper_a": ("Shuwerth north, 4,681 m", "Snow most of the year; green in July-August"),
        "upper_b": ("Shuwerth pass area, 4,725 m", "Like block A, a little less green"),
        "bare": ("Gravel terrace (bare-ground control)", "Bare ground: must FAIL the pasture test"),
    }
    rows = []
    for pid, m in modis.items():
        sf = snow.get(pid) if snow else None
        months = sf.groupby(sf.index.month).mean() if sf is not None else None
        rows.append({
            "site": pid,
            "what it is": expect.get(pid, ("", ""))[0],
            "expected": expect.get(pid, ("", ""))[1],
            "summer NDVI": round(summer_ndvi(m), 3),
            "peak NDVI": round(float(m["ndvi"].max()), 3),
            "passes pasture test": is_pasture(m),
            "Apr snow (daily)": None if months is None else round(float(months.get(4, np.nan)), 2),
            "Jun snow (daily)": None if months is None else round(float(months.get(6, np.nan)), 2),
        })
    return pd.DataFrame(rows)


# ---------------- per-year timing (for strategies) ----------------
def year_timing(m, year):
    g = m[(m["year"] == year) & (m["doy"] >= 60) & (m["doy"] <= val("season_end_doy"))].reset_index(drop=True)
    if len(g) < 8 or g["ndvi"].notna().sum() < 6:
        return None
    snow_off = None
    for i in range(len(g) - 1):
        if g.loc[i, "snow_fraction"] < val("snow_free_fraction") and g.loc[i + 1, "snow_fraction"] < val("snow_free_fraction"):
            snow_off = int(g.loc[i, "doy"])
            break
    nd = g.dropna(subset=["ndvi"])
    ymin, ymax = nd["ndvi"].min(), nd["ndvi"].max()
    peak = int(nd.loc[nd["ndvi"].idxmax(), "doy"])
    target = ymin + val("greenup_fraction") * (ymax - ymin)
    greenup = None
    for i in range(1, len(nd)):
        r, p = nd.iloc[i], nd.iloc[i - 1]
        if r["ndvi"] >= target and r["ndvi"] > p["ndvi"] and (snow_off is None or r["doy"] >= snow_off):
            greenup = int(r["doy"])
            break
    if snow_off is None or greenup is None:
        return None
    ready = max(snow_off, greenup)
    after = nd[nd["doy"] > peak]
    descent = val("calendar_descent_doy")
    for _, r in after.iterrows():
        sn = g.loc[g["doy"] == r["doy"], "snow_fraction"]
        if r["ndvi"] < ymin + 0.5 * (ymax - ymin) or (len(sn) and sn.iloc[0] >= val("snow_free_fraction")):
            descent = int(r["doy"])
            break
    return {"year": year, "snow_off": snow_off, "greenup": greenup, "ready": ready, "peak": peak, "descent": descent}


def heat_days(w, year, start_doy, end_doy):
    sub = w[(w["year"] == year) & (w["doy"] >= start_doy) & (w["doy"] < end_doy)]
    if sub["thi"].notna().sum() < 0.8 * max(1, end_doy - start_doy):
        return np.nan
    return int((sub["thi"] > val("thi_limit")).sum())


def peak_vci(m, year):
    """Mean VCI over the season's composites, each against earlier years only."""
    vals = []
    for _, r in m[(m["year"] == year) & (m["doy"] >= 150) & (m["doy"] <= 250)].iterrows():
        base = m[(m["year"] < year) & (m["doy"] == r["doy"])]["ndvi"].dropna()
        if len(base) >= val("min_baseline_years") and pd.notna(r["ndvi"]):
            vals.append(vci(r["ndvi"], base.min(), base.max()))
    return float(np.mean(vals)) if vals else np.nan


def _move_status(move_doy, ready, peak):
    tol = val("timing_tolerance_days")
    if move_doy < ready - tol:
        return "too early"
    if move_doy > peak + tol:  # composite dates mark the start of a 16-day period: allow the same tolerance
        return "too late"
    return "on time"


def compare_strategies(w_lower, m_a, m_b, snow_a=None):
    """Yearly evidence for the three strategies. Returns (per-year table, summary dict).

    Every strategy is judged by the same test: did the herd go up between the day the upper
    pasture was really ready (snow gone AND grass greening) and the day the grass peaked?
    - Snow-off comes from daily MODIS snow cover (MOD10A1) when available. It is a different
      NASA product from the 16-day NDVI composites the climate-timed rule uses, so the timed
      strategy is not judged against its own input.
    - The climate-timed rule can only act once a 16-day composite is complete, so its move
      date is the composite start + 16 days (the real data delay).
    """
    b_ok = is_pasture(m_b)
    rows = []
    for y in range(config.FIRST_YEAR, config.LAST_YEAR + 1):
        t = year_timing(m_a, y)
        if t is None:
            continue
        snow_off = daily_snow_off(snow_a, y) if snow_a is not None else t["snow_off"]
        if snow_off is None:
            continue
        ready = max(snow_off, t["greenup"])
        cal_up = int(val("calendar_ascent_doy"))
        timed_up = t["ready"] + 16
        row = {
            "year": y,
            "snow_off": snow_off,
            "snow_off_16day": t["snow_off"],
            "greenup": t["greenup"],
            "ready": ready,
            "peak": t["peak"],
            "calendar_move": cal_up,
            "timed_move": timed_up,
            "calendar_status": _move_status(cal_up, ready, t["peak"]),
            "timed_status": _move_status(timed_up, ready, t["peak"]),
            "calendar_days_off": int(max(0, ready - cal_up) + max(0, cal_up - t["peak"] - val("timing_tolerance_days"))),
            "timed_days_off": int(max(0, ready - timed_up) + max(0, timed_up - t["peak"] - val("timing_tolerance_days"))),
            "heat_days_lower_calendar": heat_days(w_lower, y, 121, cal_up),
            "heat_days_lower_timed": heat_days(w_lower, y, 121, max(121, timed_up)),
        }
        if b_ok:
            va, vb = peak_vci(m_a, y), peak_vci(m_b, y)
            row.update({"vci_a": va, "vci_b": vb})
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df, {}
    s = {"years": len(df), "snow_source": "daily MOD10A1" if snow_a is not None else "16-day MOD13Q1 reliability band", "block_b_is_pasture": b_ok}
    for k in ("calendar", "timed"):
        s[f"{k}_on_time_pct"] = round(100 * (df[f"{k}_status"] == "on time").mean())
        s[f"{k}_too_early"] = int((df[f"{k}_status"] == "too early").sum())
        s[f"{k}_too_late"] = int((df[f"{k}_status"] == "too late").sum())
        s[f"{k}_mean_days_off"] = round(float(df[f"{k}_days_off"].mean()), 1)
    s["heat_days_calendar"] = round(float(df["heat_days_lower_calendar"].mean()), 1)
    s["heat_days_timed"] = round(float(df["heat_days_lower_timed"].mean()), 1)
    s["ready_median_doy"] = int(df["ready"].median())
    s["ready_min_doy"], s["ready_max_doy"] = int(df["ready"].min()), int(df["ready"].max())
    s["peak_median_doy"] = int(df["peak"].median())
    if b_ok:
        lc = df.dropna(subset=["vci_a", "vci_b"])
        s["lowcover_years_always_a"] = int((lc["vci_a"] < val("vci_amber")).sum())
        s["lowcover_years_rotated"] = int((np.maximum(lc["vci_a"], lc["vci_b"]) < val("vci_amber")).sum())
        s["vci_years"] = len(lc)
    for k in ("snow_off", "greenup", "peak"):
        slope, p, n = sen_slope_mk(df["year"], df[k])
        s[f"{k}_trend_days_per_decade"] = None if np.isnan(slope) else round(10 * slope, 1)
        s[f"{k}_trend_p"] = None if np.isnan(p) else round(p, 3)
    return df, s


def trend_text(s, k):
    """Plain-language trend. 16-day dates move in 16-day steps, so a zero slope means 'not detectable'."""
    v, p = s.get(f"{k}_trend_days_per_decade"), s.get(f"{k}_trend_p")
    if v is None:
        return "not enough years"
    coarse = k != "snow_off" or s.get("snow_source", "").startswith("16-day")
    if p >= 0.05:
        res = " at 16-day resolution" if coarse else ""
        return f"no significant trend{res} ({v:+} days per decade, Mann-Kendall p = {p})"
    return f"{v:+} days per decade (Mann-Kendall p = {p}, significant)"


def rank_strategies(summary, goal):
    """Transparent weighted ranking on measured evidence only.

    Timing is the measured on-time share for every strategy (no strategy gets a free 1.0).
    Strategy 3 is ranked only if block B passed the pasture test; otherwise it is 'not tested'.
    """
    weights = {
        "Right timing": {"timing": 0.6, "heat": 0.2, "cover": 0.1, "effort": 0.1},
        "Less heat stress": {"timing": 0.2, "heat": 0.6, "cover": 0.1, "effort": 0.1},
        "Protect pasture cover": {"timing": 0.2, "heat": 0.1, "cover": 0.6, "effort": 0.1},
        "Least effort": {"timing": 0.2, "heat": 0.1, "cover": 0.1, "effort": 0.6},
    }[goal]
    hc, ht = summary["heat_days_calendar"], summary["heat_days_timed"]
    hmax = max(hc, ht, 1)
    b_ok = summary.get("block_b_is_pasture", False)
    if b_ok:
        n = max(summary["vci_years"], 1)
        cover_a = 1 - summary["lowcover_years_always_a"] / n
    else:
        cover_a = None
    scores = {
        "1. Existing calendar": {"timing": summary["calendar_on_time_pct"] / 100, "heat": 1 - hc / hmax, "cover": cover_a, "effort": 1.0},
        "2. Climate-timed": {"timing": summary["timed_on_time_pct"] / 100, "heat": 1 - ht / hmax, "cover": cover_a, "effort": 0.6},
    }
    if b_ok:
        scores["3. Climate-timed + rest-rotation"] = {"timing": summary["timed_on_time_pct"] / 100, "heat": 1 - ht / hmax,
                                                      "cover": 1 - summary["lowcover_years_rotated"] / n, "effort": 0.3}
    used = {c: w for c, w in weights.items() if b_ok or c != "cover"}
    tot_w = sum(used.values())
    used = {c: w / tot_w for c, w in used.items()}
    total = {k: round(sum(used[c] * v[c] for c in used), 2) for k, v in scores.items()}
    return sorted(total.items(), key=lambda kv: -kv[1]), used, scores
