"""A call-by-call simulation of the main phone queue, with callers who hang up.

Erlang C (``service.py``) assumes every caller waits as long as it takes, calls arrive evenly
and handle times are exponential. The published queue statistics reject all three: about 7%
of callers hang up, two thirds of them within 30 seconds, and at the same average wait the City
answers more calls within 30 seconds than an exponential queue would. This simulation drops
those assumptions:

- **Arrivals** are random through the nine open hours, peaked like weekday phone requests.
- **Handle times** have the day's published mean and a coefficient of variation ``cv``
  (lognormal; ``cv`` = 1 is exponential).
- **Patience**: a share ``q`` of callers are very impatient (mean ``QUICK_S`` seconds); the rest
  have a mean patience solved for each day so that the simulated abandonment rate matches the
  published one.
- **Staffing** is counted in agent-hours: a crew all day, plus one more agent in the busiest
  hours for whatever is left. The agent-hours whose simulated speed of answer matches the
  published one are that day's implied staffing, and the fewest that reach 80% of handled
  calls answered within 30 seconds are the staffing needed.
- The queue is first in, first out.

``q`` and ``cv`` are calibrated on 2019–2020 days only, against service level and the share of
hang-ups in the first 30 seconds, then checked on later days, which the fit never sees.
"""
from __future__ import annotations

import heapq
import math
import warnings
from itertools import product

import numpy as np
import pandas as pd

from .service import TARGET

THRESHOLD_S = TARGET["answer_within_s"]
QUICK_S = 10.0
CALIBRATION_END = 2020


def shifts(agent_hours: int, shares) -> list[tuple[float, float]]:
    """(start, end) seconds per agent: a crew all day, plus single hours in the busiest hours."""
    hours = len(shares)
    base, extra = divmod(int(agent_hours), hours)
    out = [(0.0, hours * 3600.0)] * base
    for h in np.sort(np.argsort(-np.asarray(shares), kind="stable")[:extra]):
        out.append((h * 3600.0, (h + 1) * 3600.0))
    return out


def simulate_day(arrivals: np.ndarray, service: np.ndarray, patience: np.ndarray,
                 agents: list[tuple[float, float]]) -> dict[str, float]:
    """Run one day (seconds, sorted by arrival); ``agents`` are (free from, shift end) pairs.

    With first-in-first-out and callers who leave without taking an agent, each caller is answered
    when the earliest agent still on shift frees up after everyone ahead who stayed, so a heap of
    agent free times gives the exact queue. A call that starts before shift end is finished.
    """
    heap = list(agents)
    heapq.heapify(heap)
    handled = abandoned = handled_sl = abandoned_sl = 0
    wait_handled = 0.0
    for t, s, p in zip(arrivals, service, patience):
        while heap and max(heap[0][0], t) >= heap[0][1]:
            heapq.heappop(heap)  # this agent's shift is over
        wait = (max(heap[0][0], t) if heap else math.inf) - t
        if wait > p:
            abandoned += 1
            abandoned_sl += p <= THRESHOLD_S
            continue
        heapq.heapreplace(heap, (t + wait + s, heap[0][1]))
        handled += 1
        wait_handled += wait
        handled_sl += wait <= THRESHOLD_S
    n = handled + abandoned
    return {"answer_s": wait_handled / handled if handled else math.inf, "abandoned": abandoned / n,
            "service_level": handled_sl / handled if handled else 0.0,
            "abandoned_early": abandoned_sl / abandoned if abandoned else np.nan}


class Day:
    """One day's random draws, reused for every staffing and patience level (common random numbers)."""

    def __init__(self, calls: int, handle_s: float, shares, q: float, cv: float, reps: int, seed: int):
        rng = np.random.default_rng(seed)
        self.shares = np.asarray(shares, dtype=float) / np.sum(shares)
        sig2 = math.log1p(cv**2)
        self.draws = []
        for _ in range(reps):
            hour = rng.choice(len(self.shares), size=calls, p=self.shares)
            t = np.sort((hour + rng.random(calls)) * 3600)
            svc = handle_s * (rng.exponential(size=calls) if cv == 1.0
                              else rng.lognormal(-sig2 / 2, math.sqrt(sig2), size=calls))
            quick = rng.random(calls) < q
            self.draws.append((t, svc, rng.exponential(size=calls), quick))

    def run(self, agent_hours: int, patient_s: float) -> dict[str, float]:
        crew = shifts(agent_hours, self.shares)
        res = [simulate_day(t, s, p * np.where(k, QUICK_S, patient_s), crew) for t, s, p, k in self.draws]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return {k: float(np.nanmean([r[k] for r in res])) for k in res[0]}

    def patience_for(self, agent_hours: int, abandoned: float, steps: int = 9) -> tuple[float, dict]:
        """Mean patience of the patient callers that gives the observed abandonment rate (bisection, log scale)."""
        lo, hi = 5.0, 20000.0
        for _ in range(steps):
            mid = math.sqrt(lo * hi)
            res = self.run(agent_hours, mid)
            lo, hi = (mid, hi) if res["abandoned"] > abandoned else (lo, mid)
        mid = math.sqrt(lo * hi)
        return mid, self.run(agent_hours, mid)


def fit_day(calls, handle_s, answer_s, abandoned, shares, q, cv, reps=3, seed=0, max_agents=20) -> dict | None:
    """Implied agent-hours (matching speed of answer) and agent-hours needed for 80% within 30 s."""
    if not all(map(math.isfinite, (calls, handle_s, answer_s, abandoned))) or calls < 10:
        return None
    day = Day(int(calls), handle_s, shares, q, cv, reps, seed)
    H = len(shares)

    def answer_at(h):
        return day.patience_for(h, abandoned)

    lo, hi = H, max_agents * H  # answer time falls as agent-hours rise
    cache = {}
    while hi - lo > 1:
        mid = (lo + hi) // 2
        cache[mid] = answer_at(mid)
        lo, hi = (mid, hi) if cache[mid][1]["answer_s"] > answer_s else (lo, mid)
    for h in (lo, hi):
        cache.setdefault(h, answer_at(h))
    h = min((lo, hi), key=lambda k: abs(math.log1p(cache[k][1]["answer_s"]) - math.log1p(answer_s)))
    patience, res = cache[h]

    lo2, hi2 = H - 1, max_agents * H  # fewest agent-hours with service level at target, same callers
    while hi2 - lo2 > 1:
        mid = (lo2 + hi2) // 2
        lo2, hi2 = (lo2, mid) if day.run(mid, patience)["service_level"] >= TARGET["service_level"] else (mid, hi2)
    return {"implied_agents": h / H, "needed_agents": hi2 / H, "patience_s": patience,
            **{f"sim_{k}": v for k, v in res.items()}}


def observed(phone: pd.DataFrame, weekdays_only: bool = True) -> pd.DataFrame:
    """Daily published figures the simulation fits and is checked against."""
    d = phone.set_index("date").sort_index()
    if weekdays_only:
        d = d[d.index.day_of_week < 5]
    d = d.dropna(subset=["calls_presented", "avg_handle_s", "avg_answer_s", "calls_abandoned"])
    d = d[d["calls_presented"] >= 10]
    return pd.DataFrame({
        "calls": d["calls_presented"], "handle_s": d["avg_handle_s"], "answer_s": d["avg_answer_s"],
        "abandoned": d["calls_abandoned"] / d["calls_presented"],
        "service_level": d["handled_within_sl"] / d["calls_handled"].replace(0, np.nan),
        "abandoned_early": d["abandoned_within_sl"] / d["calls_abandoned"].replace(0, np.nan),
    })


def fit_days(obs: pd.DataFrame, shares, q: float, cv: float, reps: int = 3, log=None) -> pd.DataFrame:
    rows = {}
    for i, (day, r) in enumerate(obs.iterrows()):
        if log and i % 250 == 0:
            log(f"simulation: day {i} of {len(obs)}")
        fit = fit_day(r["calls"], r["handle_s"], r["answer_s"], r["abandoned"], shares, q, cv, reps=reps, seed=i)
        if fit is not None:
            rows[day] = fit
    out = obs.join(pd.DataFrame.from_dict(rows, orient="index"), how="inner")
    out["gap_agents"] = out["needed_agents"] - out["implied_agents"]
    return out.rename_axis("date")


def check(fit: pd.DataFrame) -> pd.Series:
    """Errors on what the fit did not use: service level and the share of hang-ups in 30 seconds."""
    sl = (fit["sim_service_level"] - fit["service_level"]).abs()
    early = (fit["sim_abandoned_early"] - fit["abandoned_early"]).abs()
    return pd.Series({"service_level_mae": sl.mean(), "early_abandon_mae": early.mean(),
                      "service_level_corr": fit["service_level"].corr(fit["sim_service_level"]),
                      "service_level_bias": (fit["sim_service_level"] - fit["service_level"]).mean(),
                      "days": len(fit)})


def calibrate(obs: pd.DataFrame, shares, qs=(0.0, 0.05, 0.1, 0.15), cvs=(1.0, 1.5, 2.0, 2.5), every: int = 3,
              log=None) -> pd.DataFrame:
    """Score every (q, cv) on calibration-period days: service level plus early-hang-up error."""
    cal = obs[obs.index.year <= CALIBRATION_END].iloc[::every]
    rows = []
    for q, cv in product(qs, cvs):
        if log:
            log(f"calibration: q={q}, cv={cv}")
        c = check(fit_days(cal, shares, q, cv))
        rows.append({"q": q, "cv": cv, **c.to_dict(), "loss": c["service_level_mae"] + c["early_abandon_mae"]})
    return pd.DataFrame(rows).sort_values("loss", ignore_index=True)


def yearly(fit: pd.DataFrame) -> pd.DataFrame:
    """Weekday means per year of what the simulation infers, next to the published service level."""
    g = fit.groupby(fit.index.year)
    return pd.DataFrame({
        "days": g.size(), "implied_agents": g["implied_agents"].mean(), "needed_agents": g["needed_agents"].mean(),
        "gap_agents": g["gap_agents"].mean(), "service_level": g["service_level"].mean(),
        "sim_service_level": g["sim_service_level"].mean(), "patient_mean_s": g["patience_s"].median(),
    }).rename_axis("year")


def run_all(phone: pd.DataFrame, shares, log=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calibrate on 2019-2020, then fit every weekday with the chosen settings."""
    obs = observed(phone)
    cal = calibrate(obs, shares, log=log)
    best = cal.iloc[0]
    fit = fit_days(obs, shares, float(best["q"]), float(best["cv"]), log=log)
    return cal, fit
