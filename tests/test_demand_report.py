import numpy as np
import pandas as pd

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
    assert "-0.45 agents in the simulation against -0.36 by Erlang C" in text
    assert "margin of 0.35 agents before 2022 and a shortfall of 0.07" in text
    assert "15% of callers very impatient" in text and "7.1 points a day against 3.8" in text
