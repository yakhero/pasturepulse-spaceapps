"""PasturePulse configuration: pastures, thresholds and their sources.

EDIT BEFORE FETCHING: replace the pasture coordinates with points you picked on
satellite imagery (Google Maps / Google Earth, summer view) that sit on visibly
green grazing land. Wrong points (on rock, ice or river) give meaningless NDVI.
"""

VALLEY = "Shimshal"

# Sites chosen objectively in Google Earth Engine (earthengine/find_sites.js): the greenest
# 2 km box (June-August mean MODIS NDVI 2001-2025, slope < 20 deg) in each search area.
# They are satellite candidates, not confirmed grazing blocks: confirm with herders.
PASTURES = [
    {
        "id": "lower",
        "name": "Shimshal village fields (lower pasture)",
        "short": "nichli charagah",
        "tier": "lower",
        "lat": 36.43904,  # greenest box within 3 km of the village, below 3,400 m (own POWER cell: run fetch.py --power-only)
        "lon": 75.30465,
        "elevation_m": 3174,
    },
    {
        "id": "upper_a",
        "name": "Shuwerth north (upper block A)",
        "short": "Shuwerth",
        "tier": "upper",
        "lat": 36.45251,  # greenest box within 9 km of Shimshal Pass, 4,300-5,000 m
        "lon": 75.66622,
        "elevation_m": 4681,
    },
    {
        "id": "upper_b",
        "name": "Shuwerth pass area (upper block B)",
        "short": "Shuwerth B",
        "tier": "upper",
        "lat": 36.43230,  # greenest box at least 3 km from block A (Shimshal Pass coordinates)
        "lon": 75.68643,
        "elevation_m": 4725,
    },
]

# Calibration control: known bare ground (gravel terrace, checked on Google Earth 15 Nov 2026).
# Never used for advice; it must FAIL the pasture test.
CONTROLS = [
    {"id": "bare", "name": "Gravel terrace (bare-ground control)", "short": "bare", "tier": "control",
     "lat": 36.470, "lon": 75.540, "elevation_m": 3935},
]

FIRST_YEAR = 2001
LAST_YEAR = 2025

# Each threshold carries its source so the dashboard can show it.
T = {
    "thi_limit": (52.0, "Krishnan et al. 2009, Indian J. Anim. Sci. 79(8):788-790"),
    "heat_amber_days": (3, "team default"),
    "heat_red_percentile": (90.0, "team default"),
    "heat_window_days": (7, "team default"),
    "lapse_rate_c_per_km": (-6.5, "standard environmental lapse rate"),
    "vci_green": (50.0, "team default (VCI method: Kogan 1995; UN-SPIDER)"),
    "vci_amber": (35.0, "team default (VCI method: Kogan 1995; UN-SPIDER)"),
    "min_baseline_years": (5, "team default"),
    "snow_free_fraction": (0.20, "team default"),
    "greenup_fraction": (0.30, "team default"),
    "stale_weather_days": (5, "team default"),
    "stale_ndvi_days": (24, "team default"),
    "snow_min_valid": (0.5, "team default: use a day only if at least half the box is cloud-free"),
    "snow_hold_days": (15, "team default: snow-free must last 15 days, so a short melt does not count"),
    "timing_tolerance_days": (8, "team default: half a 16-day composite"),
    "pasture_min_summer_ndvi": (0.15, "calibration: bare gravel control 0.09; pasture boxes 0.21-0.31 (June-August median NDVI)"),
    "season_start_doy": (90, "team default"),
    "season_end_doy": (300, "team default"),
    # Strategy 1: the traditional calendar. Replace with the village's real dates.
    "calendar_ascent_doy": (181, "Herds reach Shuwerth at the end of June (Indus Caravan, Shimshal 'Kuch' account)"),
    "calendar_descent_doy": (273, "Pastoralism 2022 (Sept-Nov descent); team default 30 Sep"),
}


def val(key):
    return T[key][0]


def src(key):
    return T[key][1]
