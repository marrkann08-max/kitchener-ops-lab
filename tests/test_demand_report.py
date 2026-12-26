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
