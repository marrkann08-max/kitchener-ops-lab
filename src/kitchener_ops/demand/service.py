"""What the published queue statistics say about staffing.

The City publishes daily calls, average handle time and average speed of answer, but not
staffing. Erlang C links them: for a day's offered load, each number of agents implies an
average wait. Inverting that gives the number of agents that best explains the observed
wait ("implied agents"), and running it forward gives the agents needed for the City's
target of 80% of calls answered within 30 seconds.

Calls are assumed spread evenly over the open hours, so both numbers are daily averages:
peak hours need more. The implied figure is derived from the observed wait, so it tracks
service level by construction; the independent part is the need, which comes only from
call volume and handle time.
"""
from __future__ import annotations

import math

import pandas as pd

from .staffing import ServiceTarget, agents_needed, erlang_c

OPEN_HOURS = 9.0  # 8:00 to 17:00, the window that holds 83% of weekday phone requests
QUEUE = "MainCSQ"
TARGET = {"answer_within_s": 30.0, "service_level": 0.8}


def daily_calls(phone: pd.DataFrame, queue: str = QUEUE) -> pd.Series:
    """Calls presented per day on one queue, every calendar day present (missing days are NaN)."""
    d = phone[phone["queue"] == queue] if "queue" in phone else phone
    s = d.set_index("date")["calls_presented"].astype(float).sort_index()
    return s.reindex(pd.date_range(s.index[0], s.index[-1], freq="D", name="date"))


def yearly(phone: pd.DataFrame, requests_by_channel: pd.DataFrame | None = None, queue: str = QUEUE) -> pd.DataFrame:
    """Calls, handle time, speed of answer, service level and abandonment by year.

    With daily request counts by channel, also the phone requests logged per call presented,
    over the days both sources cover.
    """
    d = phone[phone["queue"] == queue] if "queue" in phone else phone
    d = d.set_index("date").sort_index()
    g = d.groupby(d.index.year)
    out = pd.DataFrame({
        "days": g.size(),
        "calls": g["calls_presented"].sum(),
        "handle_s": g.apply(lambda x: (x["avg_handle_s"] * x["calls_handled"]).sum() / x["calls_handled"].sum()),
        "answer_s": g.apply(lambda x: (x["avg_answer_s"] * x["calls_handled"]).sum() / x["calls_handled"].sum()),
        "service_level": g["handled_within_sl"].sum() / g["calls_handled"].sum(),
        "abandoned": g["calls_abandoned"].sum() / g["calls_presented"].sum(),
    })
    if requests_by_channel is not None and "Voice In" in requests_by_channel:
        both = requests_by_channel["Voice In"].reindex(d.index).dropna()
        calls = d.loc[both.index, "calls_presented"]
        out["phone_requests_per_call"] = both.groupby(both.index.year).sum() / calls.groupby(calls.index.year).sum()
    return out.rename_axis("year")


def mean_wait(agents: int, load: float, handle_s: float) -> float:
    """Erlang C average speed of answer, in seconds."""
    if agents <= load:
        return math.inf
    return erlang_c(agents, load) * handle_s / (agents - load)


def implied_agents(calls: float, handle_s: float, observed_wait_s: float, open_hours: float = OPEN_HOURS,
                   max_agents: int = 200) -> int | None:
    """Whole number of agents whose Erlang C wait is closest (on a log scale) to the observed wait."""
    if not all(map(math.isfinite, (calls, handle_s, observed_wait_s))) or calls <= 0 or handle_s <= 0:
        return None
    load = calls * handle_s / (open_hours * 3600)
    best, gap = None, math.inf
    for n in range(math.floor(load) + 1, max_agents):
        g = abs(math.log1p(mean_wait(n, load, handle_s)) - math.log1p(max(observed_wait_s, 0)))
        if g < gap:
            best, gap = n, g
        elif mean_wait(n, load, handle_s) < observed_wait_s:
            break  # waits only fall from here
    return best


def daily_staffing(phone: pd.DataFrame, open_hours: float = OPEN_HOURS, weekdays_only: bool = True) -> pd.DataFrame:
    """Per day: offered load, implied agents, agents needed for 80/30, and the gap."""
    d = phone.set_index("date").sort_index()
    if weekdays_only:
        d = d[d.index.day_of_week < 5]
    d = d.dropna(subset=["calls_presented", "avg_handle_s", "avg_answer_s"])
    out = pd.DataFrame(index=d.index)
    out["calls"] = d["calls_presented"]
    out["handle_s"] = d["avg_handle_s"]
    out["wait_s"] = d["avg_answer_s"]
    out["load_erlangs"] = d["calls_presented"] * d["avg_handle_s"] / (open_hours * 3600)
    rows = list(zip(out["calls"], out["handle_s"], out["wait_s"]))
    out["implied_agents"] = [implied_agents(c, h, w, open_hours) for c, h, w in rows]
    out["needed_agents"] = [agents_needed(c / open_hours, ServiceTarget(handle_minutes=h / 60, **TARGET)) for c, h, _ in rows]
    out["gap_agents"] = out["needed_agents"] - out["implied_agents"]
    if "pct_sl_met_handled" in d:
        out["service_level"] = d["pct_sl_met_handled"] / 100
    return out
