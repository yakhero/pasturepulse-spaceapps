"""Hero chart: was the fixed 30 June move the right day? Writes docs/hero_chart.png."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd

import config
import rules

D = "data"
P = {p["id"]: p for p in config.PASTURES}
g = json.load(open(f"{D}/lower_power_meta.json"))["grid_elevation_m"]
w = rules.prepare_weather(pd.read_csv(f"{D}/lower_weather.csv", index_col="date", parse_dates=True), g, P["lower"]["elevation_m"])
m_a = rules.prepare_modis(pd.read_csv(f"{D}/upper_a_modis.csv"))  # Shuwerth north, from import_ee.py
m_b = rules.prepare_modis(pd.read_csv(f"{D}/upper_b_modis.csv"))
snow = rules.prepare_snow(pd.read_csv(f"{D}/mod10a1_snow.csv"))
y, s = rules.compare_strategies(w, m_a, m_b, snow["upper_a"])

to_date = lambda doy: pd.Timestamp("2001-01-01") + pd.to_timedelta(doy - 1, unit="D")
fig, ax = plt.subplots(figsize=(11, 5.2), dpi=150)
tol = int(config.val("timing_tolerance_days"))
ax.fill_between(y["year"], to_date(y["ready"] - tol), to_date(y["peak"] + tol), color="#97BC62", alpha=0.18, label=f"Right window, ±{tol} days (half a 16-day composite)")
ax.fill_between(y["year"], to_date(y["ready"]), to_date(y["peak"]), color="#97BC62", alpha=0.35, label="Pasture ready → grass peak")
ax.plot(y["year"], to_date(y["ready"]), color="#2C5F2D", lw=2, marker="o", ms=4, label="Pasture ready (snow gone + greening)")
ax.plot(y["year"], to_date(y["peak"]), color="#6b8f3a", lw=1.5, ls="--", label="Grass peak")
ax.axhline(to_date(int(config.val("calendar_ascent_doy"))), color="#B85042", lw=2.2, label="Traditional move: 30 June")
miss = y[y["calendar_status"] != "on time"]
ax.scatter(miss["year"], [to_date(int(config.val("calendar_ascent_doy")))] * len(miss), s=110, facecolors="none", edgecolors="#B85042", lw=2, zorder=5)
for i, (_, r) in enumerate(miss.iterrows()):
    up = r.calendar_status == "too early"
    ax.annotate(f"{int(r.year)}: {r.calendar_status}", (r.year, to_date(int(config.val('calendar_ascent_doy')))),
                xytext=(0, 16 if up else -20), textcoords="offset points", ha="center", fontsize=8.5, color="#B85042", fontweight="bold")
ax.yaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
ax.set_xlim(2000.5, 2025.5)
n_ok = int(round(s['calendar_on_time_pct'] * s['years'] / 100))
ax.set_title(f"Shuwerth, Shimshal (4,681 m): the traditional 30 June move fell in the right window in {n_ok} of {s['years']} years", fontsize=12, loc="left")
ax.text(0, -0.13, "Snow-off: NASA MODIS MOD10A1 daily snow cover. Green-up and peak: MODIS MOD13Q1 NDVI (16-day composites, ±8 days). ~2 km box via Google Earth Engine. PasturePulse.",
        transform=ax.transAxes, fontsize=8, color="#555")
ax.legend(loc="upper left", fontsize=8, frameon=False, ncol=2)
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="y", alpha=0.25)
fig.tight_layout()
fig.savefig("docs/hero_chart.png")
print("saved docs/hero_chart.png")
