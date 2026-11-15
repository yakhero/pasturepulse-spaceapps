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
    for p in config.PASTURES:
        wf, mf, meta = DATA / f"{p['id']}_weather.csv", DATA / f"{p['id']}_modis.csv", DATA / f"{p['id']}_power_meta.json"
        if not (wf.exists() and mf.exists()):
            return None
        grid = json.loads(meta.read_text()).get("grid_elevation_m") if meta.exists() else None
        w = pd.read_csv(wf, index_col="date", parse_dates=True)
        out[p["id"]] = {
            "w": rules.prepare_weather(w, grid, p["elevation_m"]),
            "m": rules.prepare_modis(pd.read_csv(mf)),
            "grid_elev": grid,
        }
    return out


data = load()
P = {p["id"]: p for p in config.PASTURES}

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
    st.caption("Pasture coordinates are approximate until replaced with surveyed points.")

w_low, m_a, m_b = data["lower"]["w"], data["upper_a"]["m"], data["upper_b"]["m"]

# ---------------- strategies ----------------
st.header("1. Compare rotation strategies (2001-2025)")
yearly, s = rules.compare_strategies(w_low, m_a, m_b)
if not s:
    st.warning("Not enough clean MODIS seasons to compare strategies. Check the pasture coordinates.")
else:
    ranking, weights, scores = rules.rank_strategies(s, goal)
    st.write(f"Ranked for the goal **{goal}** (weights: " + ", ".join(f"{k} {v:.0%}" for k, v in weights.items()) + "). Based on "
             f"{s['years']} seasons with clean data.")
    st.write(" > ".join(f"**{name}** ({score})" for name, score in ranking))

    def trend(k):
        v, p = s.get(f"{k}_trend_days_per_decade"), s.get(f"{k}_trend_p")
        if v is None:
            return "not enough years"
        sig = "significant" if p < 0.05 else "not significant"
        return f"{v:+} days per decade (Mann-Kendall p = {p}, {sig})"

    cal_up, cal_down = int(config.val("calendar_ascent_doy")), int(config.val("calendar_descent_doy"))
    cards = {
        "1. Existing calendar": {
            "Rule": f"Move up on day {cal_up} (about 30 June, when herds traditionally reach Shuwerth) and down on day {cal_down} every year. Replace with the village's real dates.",
            "Why suggested": "It is what herders do now; the baseline every change is measured against.",
            "Evidence": f"In {s['years']} seasons the fixed date was on time in {s['calendar_on_time_pct']}% of years, too early in {s['calendar_too_early']}, too late in {s['calendar_too_late']} "
                        f"(average {s['calendar_mean_days_off']} days off). Snow-off on upper pasture A: {trend('snow_off')}.",
            "Benefits": "Familiar, no coordination cost.",
            "Information gaps": "Actual move dates per family; how far the calendar already flexes.",
            "Risks for local review": "In mismatch years the herd meets snow, or arrives after the grass has peaked.",
        },
        "2. Climate-timed": {
            "Rule": "Move up when the upper pasture is snow-free and greening; move down when greenness falls or snow returns.",
            "Why suggested": "Green-up timing shifts year to year; moving with it puts the herd on growing grass.",
            "Evidence": f"Lower-pasture days above the yak heat limit (THI 52) before ascent, May onward: {s['heat_days_calendar']} per year with the calendar vs {s['heat_days_timed']} if timed. "
                        f"Green-up: {trend('greenup')}. Peak: {trend('peak')}.",
            "Benefits": "Arrives with the grass; less heat exposure on lower pastures (Krishnan et al. 2009 link summer moves to heat relief).",
            "Information gaps": "Travel days, labour and family commitments that fix the move date.",
            "Risks for local review": "Late snowfall after an early move; 16-day satellite composites can lag by up to two weeks.",
        },
        "3. Climate-timed + rest-rotation": {
            "Rule": "As strategy 2, and each season graze the upper block with better cover and rest the other.",
            "Why suggested": "Resting low-cover ground lets vegetation and soil recover and reduces erosion.",
            "Evidence": f"Seasons when the grazed block had low cover (VCI below {config.val('vci_amber'):.0f}): {s['lowcover_years_always_a']} of {s['vci_years']} if block A is always used, "
                        f"{s['lowcover_years_rotated']} if the better block is chosen each year.",
            "Benefits": "Protects pasture cover, the soil-health side of rotation.",
            "Information gaps": "Grazing history and carrying capacity of each block; whether one block can hold the whole herd.",
            "Risks for local review": "Less forage in a season; needs agreement between families sharing the pastures.",
        },
    }
    cols = st.columns(3)
    for col, (name, card) in zip(cols, cards.items()):
        with col:
            st.subheader(name)
            for k, v in card.items():
                st.markdown(f"**{k}.** {v}")
    with st.expander("How the ranking is scored"):
        st.dataframe(pd.DataFrame(scores).T.round(2))
        st.caption("Each criterion is scored 0-1 from the evidence above; effort is a fixed team estimate (calendar 1.0, timed 0.6, rotation 0.3).")
    st.subheader("Season timing on upper pasture A, by year (day of year)")
    st.line_chart(yearly.set_index("year")[["snow_off", "greenup", "peak"]])

# ---------------- signals ----------------
st.header(f"2. Signals on {as_of.isoformat()}")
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
st.header("3. SMS the herder would receive")
fa, fb = sig["upper_a"][1], sig["upper_b"][1]
va, vb = fa.inputs.get("VCI", -1), fb.inputs.get("VCI", -1)
best = "upper_a" if va >= vb else "upper_b"
msgs = sms.advise(herd_on, sig["lower"][0], sig[best][0], sig[best][1], P[best]["short"], P["lower"]["short"])
if not msgs:
    st.info("No message today. Nothing actionable, or the deciding data is missing (PasturePulse never guesses).")
for key, pasture, rule in msgs:
    text = sms.render(key, pasture)
    st.code(text, language=None)
    st.caption(f"{len(text)}/160 characters - rule: {rule}")

# ---------------- time series ----------------
st.header("4. Evidence behind today's signals")
c1, c2 = st.columns(2)
with c1:
    pid = st.selectbox("Pasture", list(P), format_func=lambda x: P[x]["name"])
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
