"""Features for the daily demand model: calendar, holidays, weather and lagged demand.

Every lag is at least ``horizon`` days old, so a model trained on these features can
forecast ``horizon`` days ahead using only what is known on the day the forecast is made.
Weather uses the observed values for the day; in production these would be the weather
forecast, so results with weather are an upper bound (see ``WEATHER``).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CALENDAR = [
    "day_of_week", "month", "doy_sin", "doy_cos", "trend_years",
    "holiday", "days_to_holiday", "days_since_holiday", "bridge_day", "winter_break",
]
WEATHER = ["temp_max", "temp_min", "precip_mm", "rain_mm", "snow_cm", "snow_cm_prev", "snow_cm_3d", "snow_on_ground_cm"]
TREND_START = pd.Timestamp("2019-01-01")


def holiday_dates(years) -> pd.DatetimeIndex:
    """Days the City's offices are closed for a statutory holiday.

    Ontario statutory holidays (with observed dates) plus the Civic Holiday on the first
    Monday of August, which the City observes but the province does not list.
    """
    import holidays

    days = set(holidays.Canada(subdiv="ON", years=list(years), observed=True))
    for y in years:
        august = pd.date_range(f"{y}-08-01", f"{y}-08-07")
        days.add(august[august.day_of_week == 0][0].date())
    return pd.DatetimeIndex(sorted(pd.Timestamp(d) for d in days))


def _days_between(dates: pd.DatetimeIndex, events: pd.DatetimeIndex, direction: str, cap: int = 30) -> np.ndarray:
    ev = events.values
    pos = np.searchsorted(ev, dates.values, side="left" if direction == "next" else "right")
    if direction == "next":
        idx = np.clip(pos, 0, len(ev) - 1)
        gap = (ev[idx] - dates.values) / np.timedelta64(1, "D")
        gap[pos >= len(ev)] = cap
    else:
        idx = np.clip(pos - 1, 0, len(ev) - 1)
        gap = (dates.values - ev[idx]) / np.timedelta64(1, "D")
        gap[pos == 0] = cap
    return np.minimum(gap, cap).astype(int)


def calendar_features(dates: pd.DatetimeIndex) -> pd.DataFrame:
    dates = pd.DatetimeIndex(dates)
    years = range(dates.year.min() - 1, dates.year.max() + 2)
    hol = holiday_dates(years)
    doy = dates.day_of_year.to_numpy()
    f = pd.DataFrame(index=dates)
    f["day_of_week"] = dates.day_of_week
    f["month"] = dates.month
    f["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    f["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    f["trend_years"] = (dates - TREND_START).days / 365.25
    f["holiday"] = dates.isin(hol).astype(int)
    f["days_to_holiday"] = _days_between(dates, hol, "next")
    f["days_since_holiday"] = _days_between(dates, hol, "prev")
    # A weekday squeezed between a holiday and a weekend, when many people take leave.
    weekday = dates.day_of_week < 5
    prev_off = (dates - pd.Timedelta(days=1)).isin(hol) | ((dates - pd.Timedelta(days=1)).day_of_week >= 5)
    next_off = (dates + pd.Timedelta(days=1)).isin(hol) | ((dates + pd.Timedelta(days=1)).day_of_week >= 5)
    f["bridge_day"] = (weekday & ~f["holiday"].astype(bool) & prev_off & next_off).astype(int)
    f["winter_break"] = (((dates.month == 12) & (dates.day >= 24)) | ((dates.month == 1) & (dates.day <= 1))).astype(int)
    return f


def weather_features(daily_weather: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    w = daily_weather.set_index(pd.to_datetime(daily_weather["LOCAL_DATE"]).dt.normalize()).sort_index()
    w = w[~w.index.duplicated(keep="last")]
    f = pd.DataFrame(index=w.index)
    f["temp_max"] = w["MAX_TEMPERATURE"]
    f["temp_min"] = w["MIN_TEMPERATURE"]
    f["precip_mm"] = w["TOTAL_PRECIPITATION"]
    f["rain_mm"] = w["TOTAL_RAIN"]
    f["snow_cm"] = w["TOTAL_SNOW"]
    f["snow_cm_prev"] = f["snow_cm"].shift(1)
    f["snow_cm_3d"] = f["snow_cm"].rolling(3, min_periods=1).sum()
    f["snow_on_ground_cm"] = w["SNOW_ON_GROUND"]
    return f.reindex(pd.DatetimeIndex(dates))


def lag_features(y: pd.Series, horizon: int) -> pd.DataFrame:
    """Lagged demand that is at least ``horizon`` days old on the day it is used."""
    weekly = max(7, -(-horizon // 7) * 7)  # the most recent same weekday that is known
    f = pd.DataFrame(index=y.index)
    f["lag_same_weekday"] = y.shift(weekly)
    f["lag_same_weekday_2"] = y.shift(weekly + 7)
    f["mean_28d"] = y.shift(horizon).rolling(28, min_periods=14).mean()
    f["mean_91d"] = y.shift(horizon).rolling(91, min_periods=30).mean()
    same_dow = [y.shift(weekly + 7 * k) for k in range(4)]
    f["mean_same_weekday_4w"] = pd.concat(same_dow, axis=1).mean(axis=1)
    # The most recent known day and week, and whether the last week ran above or below the month.
    f["last_known"] = y.shift(horizon)
    f["mean_7d"] = y.shift(horizon).rolling(7, min_periods=4).mean()
    f["ratio_7_28"] = f["mean_7d"] / f["mean_28d"].where(f["mean_28d"] > 0)
    return f


def build(y: pd.Series, daily_weather: pd.DataFrame | None = None, horizon: int = 7) -> pd.DataFrame:
    """Feature table for the demand series ``y`` (indexed by date)."""
    parts = [calendar_features(y.index), lag_features(y, horizon)]
    if daily_weather is not None:
        parts.append(weather_features(daily_weather, y.index))
    return pd.concat(parts, axis=1)
