"""Turn contact centre requests into daily and hourly demand series.

The ``CREATE_DATE`` field is published as UTC, but its values are Kitchener wall-clock
times: requests peak 9am-4pm in the raw values and the peak does not move when daylight
saving time starts or ends. So the local time is the raw value with its UTC label dropped,
not a timezone conversion (which would shift every request 4-5 hours early).
"""
from __future__ import annotations

import pandas as pd


def local_time(created: pd.Series) -> pd.Series:
    """Kitchener wall-clock time of each request, as naive timestamps."""
    if getattr(created.dt, "tz", None) is not None:
        created = created.dt.tz_localize(None)
    return created


def full_days(times: pd.Series) -> pd.DatetimeIndex:
    """Calendar days between the first and last whole day covered by ``times``.

    The first and last days of an extract are usually partial, so both are dropped.
    """
    first = times.min().normalize() + pd.Timedelta(days=1)
    last = times.max().normalize() - pd.Timedelta(days=1)
    return pd.date_range(first, last, freq="D", name="date")


def daily_counts(requests: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Requests per day, with days that had no requests filled in as 0.

    Returns a frame indexed by date with a ``requests`` column, or one column per
    value of ``by`` (for example ``CHANNEL``) when it is given.
    """
    t = local_time(requests["CREATE_DATE"])
    days = full_days(t)
    day = t.dt.normalize().rename("date")
    if by is None:
        counts = day.value_counts().rename("requests").to_frame()
    else:
        counts = pd.crosstab(day, requests[by].fillna("Unknown"))
        counts.columns.name = None
    return counts.reindex(days, fill_value=0).astype("int64")


def hourly_counts(requests: pd.DataFrame) -> pd.DataFrame:
    """Requests per local hour over whole days, with empty hours filled in as 0."""
    t = local_time(requests["CREATE_DATE"])
    days = full_days(t)
    hours = pd.date_range(days[0], days[-1] + pd.Timedelta(hours=23), freq="h", name="hour")
    counts = t.dt.floor("h").rename("hour").value_counts().rename("requests").to_frame()
    return counts.reindex(hours, fill_value=0).astype("int64")
