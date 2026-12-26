import numpy as np
import pandas as pd

from kitchener_ops.demand.features import build, calendar_features, holiday_dates, lag_features, weather_features


def test_holidays_include_civic_holiday_and_observed_days():
    h = holiday_dates([2024])
    assert pd.Timestamp("2024-08-05") in h  # Civic Holiday, first Monday of August
    assert pd.Timestamp("2024-12-26") in h
    assert pd.Timestamp("2024-02-19") in h  # Family Day


def test_calendar_marks_holidays_and_bridge_days():
    days = pd.date_range("2024-12-20", "2025-01-03")
    f = calendar_features(days)
    assert f.loc["2024-12-25", "holiday"] == 1
    assert f.loc["2024-12-23", "days_to_holiday"] == 2
    assert f.loc["2024-12-27", "days_since_holiday"] == 1
    assert f.loc["2024-12-27", "bridge_day"] == 1  # Friday after Boxing Day
    assert f.loc["2024-12-30", "bridge_day"] == 0
    assert f.loc["2024-12-31", "winter_break"] == 1


def test_lags_never_look_inside_the_horizon():
    y = pd.Series(np.arange(60.0), index=pd.date_range("2024-01-01", periods=60))
    f = lag_features(y, horizon=7)
    day = pd.Timestamp("2024-02-20")  # y = 50
    assert f.loc[day, "lag_same_weekday"] == 43
    assert f.loc[day, "mean_28d"] == np.mean(np.arange(16, 44))
    assert f.loc[day, "last_known"] == 43
    assert f.loc[day, "mean_7d"] == np.mean(np.arange(37, 44))
    assert f.loc[day, "ratio_7_28"] == f.loc[day, "mean_7d"] / f.loc[day, "mean_28d"]
    f10 = lag_features(y, horizon=10)
    assert f10.loc[day, "lag_same_weekday"] == 36  # 14 days back keeps the weekday


def test_weather_features_align_and_lag_snow():
    w = pd.DataFrame({
        "LOCAL_DATE": pd.date_range("2024-01-01", periods=4),
        "MAX_TEMPERATURE": [1.0, 2, 3, 4], "MIN_TEMPERATURE": [-1.0, -2, -3, -4],
        "TOTAL_PRECIPITATION": [0.0, 5, 0, 0], "TOTAL_RAIN": [0.0, 0, 0, 0],
        "TOTAL_SNOW": [0.0, 10, 2, 0], "SNOW_ON_GROUND": [0.0, 8, 9, 7],
    })
    f = weather_features(w, pd.date_range("2024-01-02", periods=4))
    assert f.loc["2024-01-03", "snow_cm_prev"] == 10
    assert f.loc["2024-01-04", "snow_cm_3d"] == 12
    assert np.isnan(f.loc["2024-01-05", "temp_max"])


def test_build_combines_parts():
    y = pd.Series(1.0, index=pd.date_range("2024-01-01", periods=40))
    assert {"holiday", "lag_same_weekday"} <= set(build(y).columns)
