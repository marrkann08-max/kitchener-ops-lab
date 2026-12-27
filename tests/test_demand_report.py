import numpy as np
import pandas as pd
import pytest

from kitchener_ops.demand import model, report


def synthetic_requests(seed=0):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2023-04-01", "2024-02-29")
    rows = []
    for d in days:
        n = rng.poisson([90, 100, 95, 85, 70, 15, 12][d.day_of_week])
        hours = rng.integers(8, 17, n)
        rows += list(d + pd.to_timedelta(hours, unit="h"))
    return pd.DataFrame({"CREATE_DATE": pd.DatetimeIndex(rows).tz_localize("UTC")})


def synthetic_weather():
    days = pd.date_range("2023-01-01", "2024-03-31")
    return pd.DataFrame({
        "LOCAL_DATE": days, "MAX_TEMPERATURE": 5.0, "MIN_TEMPERATURE": -5.0, "TOTAL_PRECIPITATION": 1.0,
        "TOTAL_RAIN": 0.5, "TOTAL_SNOW": 0.5, "SNOW_ON_GROUND": 0.0,
    })


def test_build_report_has_every_section(monkeypatch):
    monkeypatch.setattr(report, "backtest", lambda *a, **kw: model.backtest(*a, max_iter=20, **kw))
    text, results = report.build_report(synthetic_requests(), synthetic_weather(), log=lambda _: None)
    assert set(results) == set(report.RUNS)
    for heading in ("## Accuracy", "### Next day (1-day horizon)", "### Week ahead (7-day horizon)",
                    "### Prediction interval", "### By day of week", "### Largest misses", "## From forecast to staff",
                    "## Limitations"):
        assert heading in text
    assert "nan" not in text.lower()
    assert text.count("## Limitations") == 1


def synthetic_phone(seed=1):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2022-06-01", "2024-02-29")
    calls = rng.poisson([400, 380, 360, 350, 300, 20, 15], (len(days), 7))[np.arange(len(days)), days.day_of_week]
    handled = (calls * 0.92).round()
    return pd.DataFrame({
        "date": days, "queue": "MainCSQ", "calls_presented": calls.astype(float), "calls_handled": handled,
        "calls_abandoned": calls - handled, "handled_within_sl": (handled * 0.8).round(), "avg_handle_s": 130.0,
        "avg_answer_s": rng.uniform(20, 60, len(days)), "pct_sl_met_handled": 80.0,
    }).drop(index=[30, 31])  # a couple of missing days, as in the real file


def test_build_report_with_phone_data(monkeypatch):
    monkeypatch.setattr(report, "backtest", lambda *a, **kw: model.backtest(*a, max_iter=20, **kw))
    monkeypatch.setattr(report, "CALLS_WARMUP_START", "2023-01-02")
    monkeypatch.setattr(report, "CALLS_TEST_START", "2023-07-03")
    requests = synthetic_requests().assign(CHANNEL="Voice In")
    text, results = report.build_report(requests, synthetic_weather(), synthetic_phone(), log=lambda _: None)
    assert set(results) == set(report.RUNS) | set(report.CALL_RUNS) | {"calls yearly", "calls staffing", "calls sensitivity"}
    for heading in ("## Phone calls", "### Calls next day (1-day horizon)", "## What the queue statistics show",
                    "### Agents on the phones", "## From forecast to staff"):
        assert heading in text
    assert "forecast calls" in text
    assert "nan" not in text.lower()


def test_gap_split_names_the_side_that_moved():
    by_year = pd.DataFrame({"needed_agents": [3.15, 3.11, 3.6, 3.9], "implied_agents": [2.81, 2.45, 2.45, 2.1]},
                           index=[2021, 2022, 2023, 2024])
    assert "fewer agent-hours on the phones" in report.gap_split(by_year, 2022)
    assert "more workload" in report.gap_split(by_year, 2023)
    assert "Both sides moved" in report.gap_split(by_year, 2024)


def test_sensitivity_lines_show_each_side_of_the_change():
    idx = pd.MultiIndex.from_product([["base", "peaked"], [2021, 2022]], names=["assumption", "year"])
    sens = pd.DataFrame({"implied": [2.8, 2.4, 2.9, 2.6], "needed": [3.1, 3.1, 3.3, 3.2]}, index=idx)
    lines = report.sensitivity_lines(sens, 2022)
    assert lines[2] == "| base | 0.30 | 0.70 | +0.00 | -0.40 |"
    assert lines[3] == "| peaked | 0.40 | 0.60 | -0.10 | -0.30 |"


def test_simulation_section_compares_with_erlang_c():
    cal = pd.DataFrame({"q": [0.15, 0.0], "cv": [2.5, 1.0], "service_level_mae": [0.038, 0.071]})
    sim = pd.DataFrame({"year": [2021, 2022, 2023], "days": [250, 250, 150], "implied_agents": [2.7, 2.25, 2.35],
                        "needed_agents": [2.35, 2.32, 2.41], "gap_agents": [-0.35, 0.07, 0.06],
                        "service_level": [0.84, 0.76, 0.75], "sim_service_level": [0.83, 0.77, 0.76]})
    ec = pd.DataFrame({"implied_agents": [2.81, 2.45, 2.55], "needed_agents": [3.15, 3.11, 3.25]}, index=[2021, 2022, 2023])
    text = "\n".join(report.simulation_section(cal, sim, ec, 2022))
    assert "-0.45 agents in the simulation, against -0.36 by Erlang C" in text
    assert "inverse estimate" in text and "Bias." not in text
    assert "margin of 0.35 agents before 2022 and a shortfall of 0.07" in text
    assert "15% of callers very impatient" in text and "7.1 points a day against 3.8" in text


def test_simulation_section_reports_bias_corrected_gap_and_checks():
    cal = pd.DataFrame({"q": [0.15, 0.0], "cv": [2.5, 1.0], "service_level_mae": [0.038, 0.071]})
    sim = pd.DataFrame({"year": [2021, 2022], "days": [250, 250], "implied_agents": [2.7, 2.25],
                        "needed_agents": [2.35, 2.32], "gap_agents": [-0.35, 0.07],
                        "service_level": [0.84, 0.76], "sim_service_level": [0.83, 0.77],
                        "implied_bias": [0.1, 0.12], "gap_bias": [-0.12, -0.13], "gap_bias_se": [0.04, 0.04],
                        "gap_bias_pooled": [-0.125, -0.125], "gap_bias_pooled_se": [0.03, 0.03],
                        "gap_corrected": [-0.23, 0.20], "gap_corrected_lo": [-0.3, 0.12], "gap_corrected_hi": [-0.15, 0.28]})
    ec = pd.DataFrame({"implied_agents": [2.81, 2.45], "needed_agents": [3.15, 3.11]}, index=[2021, 2022])
    rep = pd.DataFrame({"year": [2021, 2021, 2022, 2022], "gap_agents": [-0.35, -0.33, 0.07, 0.10],
                        "run": ["3 runs a day", "12 runs a day"] * 2})
    text = "\n".join(report.simulation_section(cal, sim, ec, 2022, {"drop": (-0.45, -0.53, -0.33), "replication": rep}))
    assert "| 2022 | 2.25 | 2.32 | +0.07 | +0.20 (+0.12 to +0.28) | +0.66 |" in text
    assert "reads the gap 0.12 agents too low (standard error 0.03)" in text
    assert "(90% interval -0.53 to -0.33, resampling whole weeks)" in text
    assert "more than 0.03 agents" in text and "a shortfall of 0.20 from 2022" in text


def test_score_table_scores_every_forecast_on_the_same_days_and_full_weeks_only():
    idx = pd.date_range("2024-01-01", periods=21)  # three Monday-to-Sunday weeks
    bt = pd.DataFrame({"actual": 100.0, "seasonal_naive": 110.0, "same_weekday_mean": 100.0, "mean": 100.0,
                       "low_day": False}, index=idx)
    bt.loc["2024-01-10", "actual"] = float("nan")  # a missing day: its forecasts must not enter a weekly total
    bt.loc["2024-01-17", "seasonal_naive"] = float("nan")  # one model has no forecast: no model is scored that day
    t = report.score_table(bt)
    assert t.loc["Gradient boosting", "weekly WAPE"] == 0
    assert t.loc["Same weekday last week", "weekly WAPE"] == pytest.approx(0.1)
    assert t.loc["Same weekday last week", "WAPE"] == pytest.approx(0.1)
