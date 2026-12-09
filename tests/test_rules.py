import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rules  # noqa: E402
import sms  # noqa: E402


def test_thi_matches_paper():
    assert rules.thi(10, 60) == pytest.approx(51.82, abs=0.01)
    assert rules.thi(11.57, 88.81) == pytest.approx(53.23, abs=0.01)  # Krishnan et al. 2009, May


def test_vci():
    assert rules.vci(0.5, 0.2, 0.8) == pytest.approx(50)


def test_lapse_correction_cools_and_moistens():
    t, rh = rules.correct_to_pasture(pd.Series([10.0]), pd.Series([50.0]), 3000, 4000)
    assert t.iloc[0] == pytest.approx(3.5)
    assert rh.iloc[0] > 50


def test_sen_slope_detects_trend():
    years = np.arange(2001, 2026)
    slope, p, n = rules.sen_slope_mk(years, 200 - 0.5 * (years - 2001))
    assert slope == pytest.approx(-0.5) and p < 0.01 and n == 25


def _weather(thi_values, end="2025-06-10"):
    idx = pd.date_range(end=end, periods=len(thi_values), freq="D")
    df = pd.DataFrame({"t2m": 10.0, "rh2m": 60.0}, index=idx)
    df = rules.prepare_weather(df, None, 3000)
    df["thi"] = thi_values
    return df


def test_heat_needs_three_days():
    assert rules.heat_signal(_weather([50, 53, 53]), "2025-06-10").level == "GREEN"
    assert rules.heat_signal(_weather([53, 53, 53]), "2025-06-10").level in ("AMBER", "RED")


def test_stale_weather_is_no_data():
    assert rules.heat_signal(_weather([53, 53, 53], end="2025-05-01"), "2025-06-10").level == "NO DATA"


def test_no_data_sends_nothing():
    nd = rules.Signal("x", "NO DATA", "missing")
    assert sms.advise("lower", nd, nd, nd, "A", "L") == []
    assert sms.advise("upper", nd, nd, nd, "A", "L") == []


def test_sms_matches_cause_and_herd_location():
    g = rules.Signal("Heat", "GREEN", "")
    grass = rules.Signal("Migration", "AMBER", "", cause="grass")
    assert sms.advise("lower", g, grass, g, "A", "L")[0][0] == "not_ready_grass"
    past = rules.Signal("Migration", "RED", "", cause="past_peak")
    assert sms.advise("upper", g, past, g, "A", "L")[0][0] == "past_peak"
    assert sms.advise("lower", g, past, g, "A", "L") == []  # herd below: no 'past peak' message


def test_all_templates_fit_one_sms():
    for key in sms.TEMPLATES:
        assert len(sms.render(key, "oonchi charagah B")) <= 160


def _snow_series(off_doy, year=2020):
    idx = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    return pd.Series(np.where(idx.dayofyear < off_doy, 0.9, 0.0), index=idx)


def test_daily_snow_off_finds_melt_day():
    assert abs(rules.daily_snow_off(_snow_series(150), 2020) - 150) <= 8


def test_short_melt_does_not_count():
    s = _snow_series(170)
    s[(s.index.dayofyear >= 120) & (s.index.dayofyear < 127)] = 0.0  # one week of melt, then snow again
    assert rules.daily_snow_off(s, 2020) > 160


def test_bare_ground_fails_pasture_test():
    dates = pd.date_range("2010-01-01", "2012-12-31", freq="16D")
    bare = rules.prepare_modis(pd.DataFrame({"date": dates, "ndvi": 0.08}))
    grass = rules.prepare_modis(pd.DataFrame({"date": dates, "ndvi": np.where(dates.month.isin([6, 7, 8]), 0.25, 0.05)}))
    assert not rules.is_pasture(bare) and rules.is_pasture(grass)


def test_move_status_window():
    assert rules._move_status(150, 170, 200) == "too early"
    assert rules._move_status(165, 170, 200) == "on time"  # within the 8-day tolerance
    assert rules._move_status(205, 170, 200) == "on time"  # within tolerance after the peak composite
    assert rules._move_status(215, 170, 200) == "too late"
