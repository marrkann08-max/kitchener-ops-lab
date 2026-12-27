import numpy as np
import pandas as pd
import pytest

from kitchener_ops.demand.baselines import same_weekday_mean, seasonal_naive
from kitchener_ops.demand.metrics import interval_scores, pinball, point_scores


def weekly_series(weeks=8):
    pattern = [100, 120, 110, 90, 80, 20, 10]
    return pd.Series(np.tile(pattern, weeks).astype(float), index=pd.date_range("2024-01-01", periods=7 * weeks))


def test_baselines_are_exact_on_a_repeating_week():
    y = weekly_series()
    for f in (seasonal_naive, same_weekday_mean):
        pred = f(y, horizon=7).dropna()
        assert len(pred) > 0
        assert (pred == y[pred.index]).all()


def test_point_scores():
    s = point_scores([10, 20], [12, 16])
    assert s["mae"] == 3
    assert s["wape"] == pytest.approx(6 / 30)
    assert s["bias"] == pytest.approx(-2 / 30)


def test_pinball_and_interval():
    assert pinball([10], [8], 0.9) == pytest.approx(1.8)
    assert pinball([10], [12], 0.9) == pytest.approx(0.2)
    s = interval_scores([1, 5, 9], [0, 0, 0], [4, 6, 8])
    assert s["coverage"] == pytest.approx(1 / 3 + 1 / 3)
    assert s["mean_width"] == 6


def test_scores_skip_missing_days():
    s = point_scores([10, np.nan, 20], [12, 50, np.nan])
    assert s["mae"] == 2 and s["wape"] == pytest.approx(0.2)
    assert interval_scores([1, np.nan], [0, 0], [2, 2])["coverage"] == 1
