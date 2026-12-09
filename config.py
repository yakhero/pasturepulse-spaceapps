"""PasturePulse configuration: pastures, thresholds and their sources.

EDIT BEFORE FETCHING: replace the pasture coordinates with points you picked on
satellite imagery (Google Maps / Google Earth, summer view) that sit on visibly
green grazing land. Wrong points (on rock, ice or river) give meaningless NDVI.
"""

VALLEY = "Shimshal"

PASTURES = [
    {
        "id": "lower",
        "name": "Shimshal village and spring grazing",
        "short": "nichli charagah",
        "tier": "lower",
        "lat": 36.4366,  # Shimshal village (Wikipedia)
        "lon": 75.3260,
        "elevation_m": 3113,
    },
    {
        "id": "upper_a",
        "name": "Shuwerth (Shimshal Pamir)",
        "short": "Shuwerth",
        "tier": "upper",
        "lat": 36.4333,  # Shimshal Pass area on the Pamir plateau (Wikipedia pass coordinates)
        "lon": 75.6875,
        "elevation_m": 4735,
    },
    {
        "id": "upper_b",
        "name": "Block B (placeholder: bare gravel terrace, fails the pasture test)",
        "short": "Shuizherav",
        "tier": "upper",
        "lat": 36.470,  # Checked on Google Earth 15 Nov 2026: bare gravel at ~3,935 m. Replace with a grassy point.
        "lon": 75.540,  # ESTIMATE
        "elevation_m": 4300,  # ESTIMATE
    },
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
    "pasture_min_summer_ndvi": (0.15, "calibration: bare gravel site 0.09, Shuwerth pasture 0.19 (June-August mean)"),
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
