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


def needed_hours(day: Day, patience_s: float, H: int, max_agents: int = 20) -> int:
    """Fewest agent-hours whose simulated service level reaches the target, with these callers."""
    lo, hi = H - 1, max_agents * H
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if day.run(mid, patience_s)["service_level"] >= TARGET["service_level"] else (mid, hi)
    return hi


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

    return {"implied_agents": h / H, "needed_agents": needed_hours(day, patience, H, max_agents) / H, "patience_s": patience,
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


def fit_days(obs: pd.DataFrame, shares, q: float, cv: float, reps: int = 3, log=None, seed: int = 0) -> pd.DataFrame:
    rows = {}
    for i, (day, r) in enumerate(obs.iterrows()):
        if log and i % 250 == 0:
            log(f"simulation: day {i} of {len(obs)}")
        fit = fit_day(r["calls"], r["handle_s"], r["answer_s"], r["abandoned"], shares, q, cv, reps=reps, seed=seed + i)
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


def week_draws(fit: pd.DataFrame, col: str, n: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Bootstrap draws of each year's mean ``col``, resampling whole weeks within the year.

    Days in the same week share staff and weather, so they are not independent; resampling
    weeks keeps that dependence. Returns ``n`` rows, one column per year.
    """
    rng = np.random.default_rng(seed)
    out = {}
    for year, d in fit.groupby(fit.index.year):
        weeks = d[col].groupby(d.index.to_period("W")).agg(["sum", "size"])
        pick = rng.integers(0, len(weeks), size=(n, len(weeks)))
        out[year] = weeks["sum"].to_numpy()[pick].sum(axis=1) / weeks["size"].to_numpy()[pick].sum(axis=1)
    return pd.DataFrame(out)


def yearly(fit: pd.DataFrame, level: float = 0.9) -> pd.DataFrame:
    """Weekday means per year of what the simulation infers, next to the published service level.

    ``gap_lo`` and ``gap_hi`` are a ``level`` interval for the yearly mean gap from week_draws.
    """
    g = fit.groupby(fit.index.year)
    a = (1 - level) / 2
    gap = week_draws(fit, "gap_agents").quantile([a, 1 - a])
    return pd.DataFrame({
        "days": g.size(), "implied_agents": g["implied_agents"].mean(), "needed_agents": g["needed_agents"].mean(),
        "gap_agents": g["gap_agents"].mean(), "service_level": g["service_level"].mean(),
        "sim_service_level": g["sim_service_level"].mean(), "patient_mean_s": g["patience_s"].median(),
        "gap_lo": gap.iloc[0], "gap_hi": gap.iloc[1],
    }).rename_axis("year")


def drop_interval(fit: pd.DataFrame, year: int, level: float = 0.9) -> tuple[float, float, float]:
    """Change in mean implied agents from ``year - 1`` to ``year``, with a week-bootstrap interval."""
    d = week_draws(fit, "implied_agents")
    diff = d[year] - d[year - 1]
    a = (1 - level) / 2
    g = fit.groupby(fit.index.year)["implied_agents"].mean()
    return float(g[year] - g[year - 1]), float(diff.quantile(a)), float(diff.quantile(1 - a))


def replication_check(obs: pd.DataFrame, shares, q: float, cv: float, every: int = 5, reps: int = 12,
                      log=None) -> pd.DataFrame:
    """Refit every ``every``-th day with fresh random callers, and with ``reps`` runs a day.

    If three runs a day were too few, the yearly figures would move between seeds or with more
    runs. Returns yearly means of implied agents, needed agents and the gap for each run.
    """
    sample = obs.iloc[::every]
    runs = {"3 runs a day": (3, 0), "3 runs a day, other callers": (3, 100_000), f"{reps} runs a day": (reps, 200_000)}
    rows = []
    for label, (r, seed) in runs.items():
        if log:
            log(f"replication check: {label}")
        fit = fit_days(sample, shares, q, cv, reps=r, seed=seed)
        y = fit.groupby(fit.index.year)[["implied_agents", "needed_agents", "gap_agents"]].mean()
        rows.append(y.assign(run=label).reset_index(names="year"))
    return pd.concat(rows, ignore_index=True)


def identifiability(shares, q: float, cv: float, calls: int = 500, handle_s: float = 130.0,
                    agent_hours=(20, 24, 28), patience_s=(150.0, 400.0, 1200.0), seeds=(1, 2, 3),
                    reps: int = 3) -> pd.DataFrame:
    """Can staffing and patience be told apart? Simulate days with known values, then fit them.

    Each synthetic day is one run, as a real day is, and is fitted with other random callers,
    so the fit cannot simply undo its own draws. Errors per day show the noise in one day's
    reading; their mean shows any bias that averaging over a year would not remove.
    """
    H = len(shares)
    rows = []
    for h, pat, s in product(agent_hours, patience_s, seeds):
        truth = Day(calls, handle_s, shares, q, cv, 1, seed=s).run(h, pat)
        need = needed_hours(Day(calls, handle_s, shares, q, cv, 12, seed=5000 + s), pat, H) / H
        fit = fit_day(calls, handle_s, truth["answer_s"], truth["abandoned"], shares, q, cv, reps=reps, seed=1000 + s)
        if fit is None:
            continue
        rows.append({"agents": h / H, "patience_s": pat, "seed": s, "answer_s": truth["answer_s"],
                     "abandoned": truth["abandoned"], "fit_agents": fit["implied_agents"],
                     "fit_patience_s": fit["patience_s"], "gap": need - h / H,
                     "fit_gap": fit["needed_agents"] - fit["implied_agents"]})
    return pd.DataFrame(rows)


def run_all(phone: pd.DataFrame, shares, log=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calibrate on 2019-2020, then fit every weekday with the chosen settings."""
    obs = observed(phone)
    cal = calibrate(obs, shares, log=log)
    best = cal.iloc[0]
    fit = fit_days(obs, shares, float(best["q"]), float(best["cv"]), log=log)
    return cal, fit


def bias_check(fit: pd.DataFrame, shares, q: float, cv: float, per_year: int = 40, seed: int = 0,
               log=None) -> pd.DataFrame:
    """Parametric bootstrap of the fit's bias, per year, at the values it found.

    For a sample of fitted days, simulate one day (one run, as a real day is) with the day's
    calls, handle time, implied agent-hours and patience, then fit it as if it were published.
    The truth is known, so the mean errors in implied agents and in the gap are the bias of the
    method at that year's conditions. Fitting one day's wait to a simulated average overstates
    agents: a single day's wait is skewed, usually below its long-run mean.
    """
    H = len(shares)
    rng = np.random.default_rng(seed)
    rows = []
    for year, d in fit.groupby(fit.index.year):
        if log:
            log(f"bias check: {year}")
        pick = d.iloc[np.sort(rng.choice(len(d), size=min(per_year, len(d)), replace=False))]
        for i, (day, r) in enumerate(pick.iterrows()):
            calls, h, pat = int(r["calls"]), int(round(r["implied_agents"] * H)), float(r["patience_s"])
            s1 = seed + 10_000 * (year % 100) + i
            truth = Day(calls, r["handle_s"], shares, q, cv, 1, seed=s1).run(h, pat)
            need = needed_hours(Day(calls, r["handle_s"], shares, q, cv, 12, seed=s1 + 500_000), pat, H) / H
            refit = fit_day(calls, r["handle_s"], truth["answer_s"], truth["abandoned"], shares, q, cv, seed=s1 + 900_000)
            if refit is None:
                continue
            rows.append({"year": year, "date": day, "implied_error": refit["implied_agents"] - h / H,
                         "gap_error": (refit["needed_agents"] - refit["implied_agents"]) - (need - h / H)})
    e = pd.DataFrame(rows)
    g = e.groupby("year")
    return pd.DataFrame({"days": g.size(), "implied_bias": g["implied_error"].mean(),
                         "gap_bias": g["gap_error"].mean(),
                         "gap_bias_se": g["gap_error"].std() / np.sqrt(g.size())})


def correct_gap(years: pd.DataFrame, bias: pd.DataFrame, level: float = 0.9) -> pd.DataFrame:
    """Subtract the pooled bias from each year's gap and widen its interval by the bias's own error.

    Per-year bias estimates rest on 40 days each and do not differ by more than their noise,
    so one pooled bias, weighted by days, corrects every year. Its standard error is added to
    the week-bootstrap interval in quadrature.
    """
    from statistics import NormalDist

    w = bias["days"]
    pooled = float((bias["gap_bias"] * w).sum() / w.sum())
    se = float(np.sqrt(((bias["gap_bias_se"] * w) ** 2).sum()) / w.sum())
    z = NormalDist().inv_cdf(0.5 + level / 2)
    out = years.join(bias[["implied_bias", "gap_bias", "gap_bias_se"]])
    out["gap_bias_pooled"], out["gap_bias_pooled_se"] = pooled, se
    out["gap_corrected"] = out["gap_agents"] - pooled
    out["gap_corrected_lo"] = out["gap_corrected"] - np.hypot(out["gap_agents"] - out["gap_lo"], z * se)
    out["gap_corrected_hi"] = out["gap_corrected"] + np.hypot(out["gap_hi"] - out["gap_agents"], z * se)
    return out
