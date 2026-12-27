"""From forecast demand to staff: Erlang C agents per hour, then a minimum-cost shift plan.

The open data has no handle times, call counts or staffing levels, so the staffing
parameters below are assumptions to be replaced with the City's own figures. The method
is the useful part; the numbers it produces are only as good as those inputs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ServiceTarget:
    handle_minutes: float = 6.0  # average talk plus wrap-up time per contact
    answer_within_s: float = 60.0  # service level threshold
    service_level: float = 0.8  # share of contacts answered within the threshold
    shrinkage: float = 0.3  # share of paid time not available for contacts (breaks, training, leave)
    contacts_per_request: float = 1.0  # contacts arriving for every logged request


def erlang_c(agents: int, traffic: float) -> float:
    """Probability a contact has to wait, with ``traffic`` Erlangs offered to ``agents`` agents."""
    if traffic <= 0:
        return 0.0
    if agents <= traffic:
        return 1.0
    # Erlang B by the stable recurrence, then convert to Erlang C.
    b = 1.0
    for k in range(1, agents + 1):
        b = traffic * b / (k + traffic * b)
    return agents * b / (agents - traffic * (1 - b))


def service_level(agents: int, traffic: float, handle_s: float, answer_within_s: float) -> float:
    if traffic <= 0:
        return 1.0
    if agents <= traffic:
        return 0.0
    return 1 - erlang_c(agents, traffic) * math.exp(-(agents - traffic) * answer_within_s / handle_s)


def agents_needed(contacts_per_hour: float, target: ServiceTarget = ServiceTarget()) -> int:
    """Fewest agents on the phones to meet the service level for one hour of contacts."""
    traffic = contacts_per_hour * target.handle_minutes / 60
    if traffic <= 0:
        return 0
    n = max(1, math.floor(traffic) + 1)
    handle_s = target.handle_minutes * 60
    while service_level(n, traffic, handle_s, target.answer_within_s) < target.service_level:
        n += 1
    return n


def hourly_profile(hourly: pd.Series, weeks: int = 12) -> pd.DataFrame:
    """Share of each day's requests that falls in each hour, by weekday, over the last ``weeks`` weeks."""
    recent = hourly[hourly.index >= hourly.index[-1].normalize() - pd.Timedelta(weeks=weeks)]
    by = recent.groupby([recent.index.day_of_week, recent.index.hour]).sum().unstack(fill_value=0)
    by = by.reindex(columns=range(24), fill_value=0)
    return by.div(by.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)


def hourly_requirement(daily_forecast: pd.Series, profile: pd.DataFrame, target: ServiceTarget = ServiceTarget(),
                       open_hours: range = range(8, 17)) -> pd.DataFrame:
    """Agents to schedule for each open hour of each forecast day, after shrinkage."""
    rows = []
    for day, total in daily_forecast.items():
        shares = profile.loc[day.day_of_week]
        for h in open_hours:
            contacts = total * shares[h] * target.contacts_per_request
            on_phone = agents_needed(contacts, target)
            rows.append({"date": day, "hour": h, "contacts": contacts, "on_phone": on_phone,
                         "scheduled": math.ceil(on_phone / (1 - target.shrinkage))})
    return pd.DataFrame(rows)


def plan_shifts(requirement: pd.Series, shift_hours: int = 8,
                earliest: int | None = None, latest: int | None = None) -> pd.Series:
    """Fewest staff, by shift start hour, so every hour is covered (an integer program).

    ``requirement`` is indexed by hour of day. A shift starting at ``s`` covers hours
    ``s`` to ``s + shift_hours - 1``; starts are limited so shifts stay inside the open hours.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    hours = list(requirement.index)
    earliest = hours[0] if earliest is None else earliest
    latest = hours[-1] - shift_hours + 1 if latest is None else latest
    latest = max(latest, earliest)
    starts = list(range(earliest, latest + 1))
    cover = np.array([[1.0 if s <= h < s + shift_hours else 0.0 for s in starts] for h in hours])
    res = milp(
        c=np.ones(len(starts)),
        constraints=LinearConstraint(cover, lb=requirement.to_numpy(float), ub=np.inf),
        integrality=np.ones(len(starts)),
        bounds=Bounds(0, np.inf),
    )
    if not res.success:
        raise ValueError(f"no shift plan covers the requirement: {res.message}")
    return pd.Series(np.round(res.x).astype(int), index=pd.Index(starts, name="start_hour"), name="staff")


def plan_shift_mix(requirement: pd.Series, lengths=(8, 4)) -> pd.Series:
    """Fewest paid hours that cover every hour, mixing shift lengths (an integer program).

    Returns staff counts indexed by (shift length, start hour). Among plans with equal paid
    hours, fewer people wins.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    hours = list(requirement.index)
    shifts = [(n, s) for n in lengths for s in range(hours[0], hours[-1] - n + 2)]
    if not shifts:
        raise ValueError("no shift length fits inside the open hours")
    cover = np.array([[1.0 if s <= h < s + n else 0.0 for n, s in shifts] for h in hours])
    res = milp(
        c=np.array([n + 0.01 for n, _ in shifts]),
        constraints=LinearConstraint(cover, lb=requirement.to_numpy(float), ub=np.inf),
        integrality=np.ones(len(shifts)),
        bounds=Bounds(0, np.inf),
    )
    if not res.success:
        raise ValueError(f"no shift plan covers the requirement: {res.message}")
    return pd.Series(np.round(res.x).astype(int), index=pd.MultiIndex.from_tuples(shifts, names=["hours", "start_hour"]),
                     name="staff")


def week_plan(daily_forecast: pd.Series, profile: pd.DataFrame, target: ServiceTarget = ServiceTarget(),
              open_hours: range = range(8, 17), shift_hours: int = 8, part_time_hours: int | None = None) -> pd.DataFrame:
    """One row per forecast day: demand, peak agents needed, staff to schedule and their shift starts.

    With ``part_time_hours``, shorter shifts may be mixed in and the plan minimises paid hours.
    """
    req = hourly_requirement(daily_forecast, profile, target, open_hours)
    rows = []
    for day, g in req.groupby("date"):
        need = g.set_index("hour")["scheduled"]
        if part_time_hours:
            mix = plan_shift_mix(need, (shift_hours, part_time_hours))
            mix = mix[mix > 0]
            starts = ", ".join(f"{c}×{s:02d}:00 ({n}h)" for (n, s), c in mix.items())
            staff, paid = int(mix.sum()), int(sum(n * c for (n, _), c in mix.items()))
        else:
            plan = plan_shifts(need, shift_hours=shift_hours)
            starts = ", ".join(f"{n}×{h:02d}:00" for h, n in plan.items() if n)
            staff, paid = int(plan.sum()), int(plan.sum()) * shift_hours
        rows.append({"date": day, "forecast": daily_forecast[day], "peak contacts/hour": g["contacts"].max(),
                     "peak on phones": g["on_phone"].max(), "staff": staff, "paid hours": paid,
                     "needed hours": int(need.sum()), "shift starts": starts or "none"})
    return pd.DataFrame(rows).set_index("date")
