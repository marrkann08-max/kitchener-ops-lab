"""Simple forecasts every model has to beat. Each uses only data at least ``horizon`` days old."""
from __future__ import annotations

import pandas as pd

from .features import lag_features


def seasonal_naive(y: pd.Series, horizon: int = 7) -> pd.Series:
    """The most recent known value for the same weekday."""
    return lag_features(y, horizon)["lag_same_weekday"].rename("seasonal_naive")


def same_weekday_mean(y: pd.Series, horizon: int = 7) -> pd.Series:
    """Mean of the last four known values for the same weekday."""
    return lag_features(y, horizon)["mean_same_weekday_4w"].rename("same_weekday_mean")


BASELINES = {"seasonal_naive": seasonal_naive, "same_weekday_mean": same_weekday_mean}
