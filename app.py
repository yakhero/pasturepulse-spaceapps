"""PasturePulse dashboard. Run:  streamlit run app.py"""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import config
import rules
import sms

DATA = Path(__file__).parent / "data"
LEVEL_COLOR = {"GREEN": "#2e7d32", "AMBER": "#ef8f00", "RED": "#c62828", "NO DATA": "#757575", "OFF SEASON": "#9e9e9e"}

st.set_page_config(page_title="PasturePulse", layout="wide")


@st.cache_data
def load():
    out = {}
    for p in config.PASTURES + config.CONTROLS:
        wf, mf, meta = DATA / f"{p['id']}_weather.csv", DATA / f"{p['id']}_modis.csv", DATA / f"{p['id']}_power_meta.json"
        if not mf.exists() or (p in config.PASTURES and not wf.exists()):
            return None
        d = {"m": rules.prepare_modis(pd.read_csv(mf))}
        if wf.exists():
            grid = json.loads(meta.read_text()).get("grid_elevation_m") if meta.exists() else None
            d["w"] = rules.prepare_weather(pd.read_csv(wf, index_col="date", parse_dates=True), grid, p["elevation_m"])
            d["grid_elev"] = grid
        out[p["id"]] = d
    snow_file = DATA / "mod10a1_snow.csv"
    snow = rules.prepare_snow(pd.read_csv(snow_file)) if snow_file.exists() else None
    return out, snow


loaded = load()
data, snow = loaded if loaded else (None, None)
P = {p["id"]: p for p in config.PASTURES + config.CONTROLS}

st.title("PasturePulse")
st.caption(f"Grazing-rotation decision support for yak herders in {config.VALLEY}, Gilgit-Baltistan, built on NASA MODIS and NASA POWER data. "
           "It supports, and does not replace, herders' own judgment.")

if data is None:
    st.error("No data yet. Run `python fetch.py` first, then reload this page.")
    st.stop()

with st.sidebar:
    st.header("Settings")
    as_of = st.date_input("Advice as of", value=date(2025, 6, 10), min_value=date(2006, 1, 1), max_value=date.today())
    herd_on = st.radio("Where is the herd now?", ["lower", "upper"], format_func=lambda x: "Lower (spring) pasture" if x == "lower" else "Upper (summer) pasture")
    goal = st.selectbox("Herder's main goal", ["Right timing", "Less heat stress", "Protect pasture cover", "Least effort"])
    st.caption("Pasture boxes are the greenest 2 km boxes found by satellite, not yet confirmed by herders.")

w_low, m_a, m_b = data["lower"]["w"], data["upper_a"]["m"], data["upper_b"]["m"]

# ---------------- calibration ----------------
st.header("1. Can the satellite see these places? (calibration)")
cal = rules.calibration_table({pid: data[pid]["m"] for pid in data}, snow)
st.dataframe(cal, hide_index=True, width="stretch")
st.caption(f"Pasture test: June-August mean NDVI at least {config.val('pasture_min_summer_ndvi')} "
           f"({config.src('pasture_min_summer_ndvi')}). Snow columns: share of each ~2 km box under snow, daily MODIS (MOD10A1), 2001-2025.")
bad = [P[p["id"]]["name"] for p in config.PASTURES if not rules.is_pasture(data[p["id"]]["m"])]
if all(not rules.is_pasture(data[c["id"]]["m"]) for c in config.CONTROLS):
    st.success("The bare-ground control fails the pasture test, as it should.")
else:
    st.error("Calibration problem: the bare-ground control passes the pasture test.")
if bad:
    st.warning("These boxes fail the pasture test, so their forage signals are not meaningful: " + "; ".join(bad))

# ---------------- strategies ----------------
st.header("2. Compare rotation strategies (2001-2025)")
yearly, s = rules.compare_strategies(w_low, m_a, m_b, snow["upper_a"] if snow else None)
if not s:
    st.warning("Not enough clean seasons to compare strategies. Check the pasture coordinates.")
else:
    ranking, weights, scores = rules.rank_strategies(s, goal)
    st.write(f"Ranked for the goal **{goal}** (weights: " + ", ".join(f"{k} {v:.0%}" for k, v in weights.items()) + f"). "
             f"Based on {s['years']} seasons. Snow-off from {s['snow_source']}.")
    st.write(" > ".join(f"**{name}** ({score})" for name, score in ranking))

    def d(doy):
        return (pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(doy) - 1)).strftime("%d %b")

    cal_up = int(config.val("calendar_ascent_doy"))
    cards = {
        "1. Existing calendar": {
            "Rule": f"Move up on {d(cal_up)} every year (herds traditionally reach Shuwerth at the end of June). Replace with the village's real dates.",
            "Evidence": f"On time in {s['calendar_on_time_pct']}% of {s['years']} years (too early {s['calendar_too_early']}, too late {s['calendar_too_late']}). "
                        f"'On time' = after the pasture was really ready (snow gone and greening, median {d(s['ready_median_doy'])}, range {d(s['ready_min_doy'])} to {d(s['ready_max_doy'])}) "
                        f"and before the grass peaked (median {d(s['peak_median_doy'])}).",
            "Benefits": "Familiar, no coordination cost, and already well timed in most years.",
            "Information gaps": "Actual move dates per family; how far the calendar already flexes in late years.",
            "Risks for local review": "A very late-snow year (2009 came within a week) or a very early peak could make 30 June wrong.",
        },
        "2. Climate-timed": {
            "Rule": "Move up once the upper pasture is snow-free and greening, as soon as a satellite composite shows it (16-day data delay included).",
            "Evidence": f"On time in {s['timed_on_time_pct']}% of years (too early {s['timed_too_early']}, too late {s['timed_too_late']}). "
                        f"Judged against daily snow cover, a separate NASA product from the one the rule uses.",
            "Benefits": "Catches unusual years; never moved before the snow was gone in this record.",
            "Information gaps": "Travel days, labour and family commitments that fix the move date.",
            "Risks for local review": "The 16-day delay makes it late in late years; late snowfall after a move.",
        },
        "3. Climate-timed + rest-rotation": {
            "Rule": "As strategy 2, and each season graze the upper block with better cover and rest the other.",
            "Evidence": (f"Seasons with low cover (VCI below {config.val('vci_amber'):.0f}): {s['lowcover_years_always_a']} of {s['vci_years']} if block A is always used, "
                         f"{s['lowcover_years_rotated']} if the better block is chosen each year.") if s["block_b_is_pasture"] else
                        "**Not tested.** Block B is bare gravel (it fails the pasture test above). Needs a real second grazing block.",
            "Benefits": "Protects pasture cover, the soil-health side of rotation.",
            "Information gaps": "Location, grazing history and carrying capacity of a second block.",
            "Risks for local review": "Less forage in a season; needs agreement between families sharing the pastures.",
        },
    }
    cols = st.columns(3)
    for col, (name, card) in zip(cols, cards.items()):
        with col:
            st.subheader(name)
            for k, v in card.items():
                st.markdown(f"**{k}.** {v}")
    st.markdown(f"**Heat on the lower pasture (context, not a ranking advantage):** days above the yak limit from May until the move: "
                f"{s['heat_days_calendar']} per year with the calendar, {s['heat_days_timed']} with climate timing. "
                "At 3,100 m the daily THI is above 52 on almost every summer day, so the heat SMS fires only for unusual heat.")
    st.markdown(f"**Trends 2001-2025.** Snow-off: {rules.trend_text(s, 'snow_off')}. Green-up: {rules.trend_text(s, 'greenup')}. Peak: {rules.trend_text(s, 'peak')}.")
    with st.expander("How the ranking is scored"):
        st.dataframe(pd.DataFrame(scores).T.round(2))
        st.caption("Timing = measured on-time share for every strategy. Effort is a fixed team estimate (calendar 1.0, timed 0.6, rotation 0.3).")
    st.subheader("Was 30 June the right day? Upper pasture A, each year")
    hero = yearly.set_index("year")[["ready", "peak"]].rename(columns={"ready": "Pasture ready (snow gone + greening)", "peak": "Grass peak"})
    hero["Fixed calendar (30 Jun)"] = cal_up
    st.line_chart(hero)
    st.caption("Day of year. The calendar is on time when its line sits between the two others.")

# ---------------- signals ----------------
st.header(f"3. Signals on {as_of.isoformat()}")
sig = {
    "lower": [rules.heat_signal(data["lower"]["w"], as_of), rules.forage_signal(data["lower"]["m"], as_of)],
    "upper_a": [rules.migration_signal(m_a, as_of), rules.forage_signal(m_a, as_of)],
    "upper_b": [rules.migration_signal(m_b, as_of), rules.forage_signal(m_b, as_of)],
}
cols = st.columns(3)
for col, pid in zip(cols, sig):
    with col:
        st.subheader(P[pid]["name"])
        for sg in sig[pid]:
            st.markdown(f"<span style='color:{LEVEL_COLOR[sg.level]};font-weight:700'>{sg.name}: {sg.level}</span> - {sg.reason}", unsafe_allow_html=True)
            with st.expander(f"Why: {sg.name}"):
                st.json(sg.inputs)
                st.table(pd.DataFrame(sg.thresholds, columns=["Threshold", "Value", "Source"]))

# ---------------- SMS ----------------
st.header("4. SMS the herder would receive")
fa, fb = sig["upper_a"][1], sig["upper_b"][1]
va, vb = fa.inputs.get("VCI", -1), fb.inputs.get("VCI", -1)
best = "upper_a" if (va >= vb or not rules.is_pasture(m_b)) else "upper_b"
msgs = sms.advise(herd_on, sig["lower"][0], sig[best][0], sig[best][1], P[best]["short"], P["lower"]["short"])
if not msgs:
    st.info("No message today. Nothing actionable, or the deciding data is missing (PasturePulse never guesses).")
for key, pasture, rule in msgs:
    text = sms.render(key, pasture)
    st.code(text, language=None)
    st.caption(f"{len(text)}/160 characters - rule: {rule}")

# ---------------- time series ----------------
st.header("5. Evidence behind today's signals")
c1, c2 = st.columns(2)
with c1:
    pid = st.selectbox("Site", list(P), format_func=lambda x: P[x]["name"])
    m = data[pid]["m"]
    base = m[m["year"] < as_of.year].groupby("doy")["ndvi"].agg(["min", "mean", "max"])
    cur = m[(m["year"] == as_of.year) & (m["date"] <= pd.Timestamp(as_of))].set_index("doy")["ndvi"].rename(f"{as_of.year}")
    st.caption("MODIS NDVI by day of year: this year against earlier years")
    st.line_chart(base.join(cur, how="left"))
with c2:
    w = data["lower"]["w"]
    sub = w[(w.index <= pd.Timestamp(as_of))].tail(60)[["thi", "thi_uncorrected"]].rename(columns={"thi": "THI at pasture", "thi_uncorrected": "THI at NASA POWER grid"})
    sub["Yak limit (52)"] = config.val("thi_limit")
    st.caption("Daily yak THI on the lower pasture, last 60 days")
    st.line_chart(sub)

st.map(pd.DataFrame([{"lat": p["lat"], "lon": p["lon"]} for p in config.PASTURES]), size=400)

st.divider()
st.caption("Data: NASA POWER daily (T2M, RH2M; MERRA-2 based) and NASA MODIS MOD13Q1 v061 via the ORNL DAAC MODIS web service. "
           "Yak THI: Krishnan et al. 2009. Code written with AI assistance (Claude), disclosed in the README.")
