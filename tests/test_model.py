import numpy as np
import pandas as pd
import pytest

from kitchener_ops.demand.model import DemandModel, backtest, feature_columns, low_days


def synthetic(days=420, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2019-06-01", periods=days)
    weekly = np.array([120, 130, 125, 110, 90, 30, 25])[idx.day_of_week]
    return pd.Series(rng.poisson(weekly).astype(float), index=idx)


def test_low_days_flags_weekday_collapse_but_not_weekends():
    y = synthetic(70)
    y["2019-07-26"] = 5  # Friday
    flags = low_days(y)
    assert flags["2019-07-26"]
    assert not flags[y.index.day_of_week >= 5].any()


def test_model_intervals_are_ordered():
    from kitchener_ops.demand import features as F

    y = synthetic()
    X = F.build(y, horizon=7)
    ok = X["mean_91d"].notna()
    m = DemandModel(feature_columns(False), max_iter=30).fit(X[ok], y[ok])
    p = m.predict(X[ok].tail(14))
    assert list(p.columns) == ["mean", "q10", "q90"]
    assert (p["q10"] <= p["q90"]).all() and (p["q10"] >= 0).all()


def test_backtest_covers_every_test_day_once_and_beats_noise():
    y = synthetic()
    bt = backtest(y, start="2020-05-13", horizon=7, max_iter=60)
    assert bt.index.is_unique
    assert bt.index[0] == pd.Timestamp("2020-05-13")  # a Wednesday: first origin is the start day
    assert bt.index[-1] == y.index[-1]
    mae = (bt["mean"] - bt["actual"]).abs().mean()
    assert mae < (bt["actual"] - bt["actual"].mean()).abs().mean()


def test_conformalize_restores_coverage_of_a_too_narrow_interval():
    from kitchener_ops.demand.model import conformalize

    rng = np.random.default_rng(1)
    idx = pd.date_range("2023-01-02", periods=7 * 60)
    actual = rng.normal(100, 20, len(idx))
    bt = pd.DataFrame({"actual": actual, "mean": 100.0, "q10": 95.0, "q90": 105.0}, index=idx)
    bt["origin"] = idx - pd.to_timedelta(idx.day_of_week, unit="D")
    out = conformalize(bt)
    late = out.index >= idx[200]
    raw = ((bt.actual >= bt.q10) & (bt.actual <= bt.q90))[late].mean()
    cal = ((out.actual >= out.lo) & (out.actual <= out.hi))[late].mean()
    assert raw < 0.3 and 0.72 < cal < 0.88
    first_week = out.origin == out.origin.iloc[0]
    assert (out.loc[first_week, "lo"] == out.loc[first_week, "q10"]).all()  # no history yet


def _forecast_week(y, origin, horizon):
    bt = backtest(y, "2024-01-01", horizon=horizon, end=origin + pd.Timedelta(days=6), max_iter=20)
    return bt.loc[bt["origin"] == origin, ["mean", "q10", "q90", "lo", "hi"]]


def test_week_ahead_backtest_cannot_see_the_week_it_forecasts():
    """Change every value from a refit day on: that refit's 7-day forecasts must not move."""
    y = synthetic(days=1800)  # to May 2024
    origin = pd.Timestamp("2024-03-04")  # a Monday refit
    future = y.copy()
    future[future.index >= origin] *= 5
    before, after = _forecast_week(y, origin, 7), _forecast_week(future, origin, 7)
    pd.testing.assert_frame_equal(before, after)


def test_next_day_backtest_does_see_the_day_before():
    """The same change does move next-day forecasts inside the week, so the check above has teeth."""
    y = synthetic(days=1800)  # to May 2024
    origin = pd.Timestamp("2024-03-04")
    future = y.copy()
    future[future.index >= origin] *= 5
    before, after = _forecast_week(y, origin, 1), _forecast_week(future, origin, 1)
    assert not before["mean"].iloc[1:].equals(after["mean"].iloc[1:])



@pytest.mark.parametrize("horizon,offset", [(7, 0), (7, 3), (1, 0), (1, 4)])
def test_no_forecast_moves_when_data_after_its_issue_date_changes(horizon, offset):
    """Each day's forecast and interval use only data up to ``horizon`` days before it.

    The refit's training targets, the features and the conformal scores all count: the
    week's first day is the strictest case, since its issue date is a full ``horizon``
    days before the weekly refit.
    """
    y = synthetic(days=1800)
    origin = pd.Timestamp("2024-03-04")
    day = origin + pd.Timedelta(days=offset)
    issued = day - pd.Timedelta(days=horizon)
    future = y.copy()
    future[future.index > issued] *= 5
    before, after = _forecast_week(y, origin, horizon), _forecast_week(future, origin, horizon)
    pd.testing.assert_series_equal(before.loc[day], after.loc[day])


def test_backtest_records_issue_dates():
    y = synthetic(days=900)
    bt = backtest(y, y.index[-20], horizon=7, max_iter=20)
    assert ((bt.index - bt["issued"]).dt.days == 7).all()
