"""City of Kitchener contact centre phone queue metrics (daily, per queue).

The file is a long CSV (date, queue, metric, value) with Oracle-style dates such as
``06-MAR-19``. Its rows are not reliably separated by newlines, so records are matched
by pattern rather than read line by line.
"""
from __future__ import annotations

import re

import pandas as pd
import requests

from .arcgis import make_session

URL = "https://app2.kitchener.ca/appdocs/opendata/DBADataSets/PHONE_QUEUE_METRICS.csv"
RECORD = re.compile(r'"(\d{2}-[A-Z]{3}-\d{2})","([^"]*)","([^"]*)",(-?\d+(?:\.\d+)?)')
COLUMNS = {
    "Calls Presented": "calls_presented",
    "Calls Handled": "calls_handled",
    "Calls Abandoned": "calls_abandoned",
    "Avg Handle Time": "avg_handle_s",
    "Max Handle Time": "max_handle_s",
    "Avg Speed of Answer": "avg_answer_s",
    "Avg Queue Time": "avg_queue_s",
    "Max Queue Time": "max_queue_s",
    "Service Level (sec)": "service_level_s",
    "Calls Handled < Service Level": "handled_within_sl",
    "Calls Abandoned < Service Level": "abandoned_within_sl",
    "Percentage of Service Level Met (Handled)": "pct_sl_met_handled",
    "Percentage of Calls Abandoned": "pct_abandoned",
}


def parse(text: str) -> pd.DataFrame:
    """Wide daily table, one row per date and queue, with snake_case metric columns."""
    rows = RECORD.findall(text)
    if not rows:
        raise ValueError("no phone queue records found")
    long = pd.DataFrame(rows, columns=["date", "queue", "metric", "value"])
    long["date"] = pd.to_datetime(long["date"], format="%d-%b-%y")
    long["value"] = long["value"].astype(float)
    # A few dates are published twice. Identical copies collapse; dates whose copies disagree
    # (2020-07-20 has 1,577 and 397 calls handled) cannot be resolved and are dropped.
    long = long.drop_duplicates()
    key = ["date", "queue", "metric"]
    conflicting = long.loc[long.duplicated(key, keep=False), ["date", "queue"]].drop_duplicates()
    if len(conflicting):
        drop = long.set_index(["date", "queue"]).index.isin(conflicting.set_index(["date", "queue"]).index)
        long = long[~drop]
    wide = long.pivot(index=["date", "queue"], columns="metric", values="value").reset_index()
    wide.columns.name = None
    wide = wide.rename(columns=COLUMNS).sort_values(["queue", "date"]).reset_index(drop=True)
    wide.attrs["dropped_conflicting_days"] = len(conflicting)
    return wide


def fetch(session: requests.Session | None = None) -> pd.DataFrame:
    session = session or make_session()
    r = session.get(URL, timeout=120)
    r.raise_for_status()
    return parse(r.content.decode("utf-8", errors="replace"))
