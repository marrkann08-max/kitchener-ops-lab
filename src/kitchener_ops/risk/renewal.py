"""Which mains to renew, and when: a 20-year simulation and a multi-year integer program.

Each candidate is a road segment of City-owned mains (Region mains break too, but the Region
renews them). Its break rate today comes from the break model; it then grows each year at a
rate estimated for its material, until it is renewed and drops to the rate of new PVC.
A break on it shuts off the customers its valves isolate (``segments.py``).

Strategies spend the same yearly budget:

- ``oldest``: oldest installation first, a common rule of thumb.
- ``past breaks``: most recorded breaks per km first.
- ``likelihood``: highest predicted breaks per km first (the break model alone).
- ``risk``: most customer outages avoided per dollar (likelihood x consequence).
Yearly totals swing with the winter far more than Poisson noise allows, so the chance that a
year breaks the City's target comes from a gamma-Poisson draw whose year-to-year spread is
measured on the break history. ``lp_bound`` solves the linear relaxation of the multi-year
renewal program, an upper bound on what any plan can avoid, to show how far a simple priority
rule is from the best possible plan.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .model import WINDOW_YEARS

# 2025 Asset Management Plan, Table 17.1: mains replacement value $1,254.0M (2025 dollars),
# spread over the City-owned and jointly owned main length in the inventory.
MAINS_REPLACEMENT_VALUE = 1_254.0e6
TARGET_PER_100KM = 9.0  # 2025 AMP proposed level of service: watermain breaks per 100 km, below 9.0
HORIZON = 20
STRATEGIES = ("oldest", "past breaks", "likelihood", "risk")


def growth_rates(snaps: pd.DataFrame, materials=None, floor: float = 0.0) -> pd.Series:
    """Yearly growth in break rate with age, per material, within install-decade cohorts.

    Comparing pipes of the same cohort over time keeps newer, better-built pipes from posing as
    young ones. Rates fall for some materials because the worst pipes are renewed; the simulation
    renews pipes itself, so growth is floored at ``floor`` to avoid counting that twice.
    """
    from sklearn.linear_model import PoissonRegressor

    d = snaps.assign(age=snaps["cutoff"].dt.year - snaps["install_year"])
    d = d[d["age"].between(0, 120) & d["install_year"].notna()]
    d = d.assign(decade=(d["install_year"] // 10 * 10).astype("Int64").astype(str))
    out = {}
    for m in materials if materials is not None else d["material"].astype(str).unique():
        g = d[d["material"].astype(str) == m]
        if g["future_breaks"].sum() < 30:
            continue
        X = pd.get_dummies(g[["decade"]]).astype(float).assign(age=g["age"].to_numpy())
        y = g["future_breaks"] / (g["length_m"] / 1000) / WINDOW_YEARS
        r = PoissonRegressor(alpha=1e-6, max_iter=1000).fit(X, y, sample_weight=g["length_m"] / 1000 * WINDOW_YEARS)
        out[m] = max(float(np.expm1(r.coef_[-1])), floor)
    return pd.Series(out, name="growth").sort_index()


def candidates(now: pd.DataFrame, pipe_customers: pd.Series, growth: pd.Series, new_rate_per_km: float,
               unit_cost: float) -> pd.DataFrame:
    """One row per road segment: km, cost, breaks per year now, growth, customers out per break.

    ``now`` is today's snapshot with ``expected`` breaks over the next window; ``pipe_customers``
    maps ``pipe_id`` to customers shut off by a break on it. Region-owned mains are kept as a
    fixed background (``renewable`` False).
    """
    d = now.assign(rate=now["expected"] / WINDOW_YEARS,
                   customers=now["pipe_id"].map(pipe_customers).fillna(0),
                   g=now["material"].astype(str).map(growth).fillna(growth.median()),
                   renewable=~now["ownership"].astype(str).str.upper().eq("REGION"))
    d["rate_x_customers"] = d["rate"] * d["customers"]
    d["rate_x_g"] = d["rate"] * d["g"]
    d["year_x_len"] = d["install_year"] * d["length_m"]
    d["year_len"] = d["length_m"].where(d["install_year"].notna(), 0)
    u = d.groupby(["segment", "renewable"], observed=True).agg(
        km=("length_m", lambda s: s.sum() / 1000), rate=("rate", "sum"), rate_x_customers=("rate_x_customers", "sum"),
        rate_x_g=("rate_x_g", "sum"), past_breaks=("breaks_all", "sum"), year_x_len=("year_x_len", "sum"),
        year_len=("year_len", "sum"), pipes=("pipe_id", "size")).reset_index()
    u["customers_per_break"] = (u["rate_x_customers"] / u["rate"].replace(0, np.nan)).fillna(0)
    u["growth"] = (u["rate_x_g"] / u["rate"].replace(0, np.nan)).fillna(growth.median())
    u["installed"] = u["year_x_len"] / u["year_len"].replace(0, np.nan)
    u["cost"] = u["km"] * 1000 * unit_cost
    u["new_rate"] = u["km"] * new_rate_per_km
    return u.drop(columns=["rate_x_customers", "rate_x_g", "year_x_len", "year_len"])


def rates(u: pd.DataFrame, years: int = HORIZON) -> np.ndarray:
    """Breaks per year for every candidate (rows) in years 0..years-1 if never renewed."""
    t = np.arange(years)
    return u["rate"].to_numpy()[:, None] * (1 + u["growth"].to_numpy()[:, None]) ** t[None, :]


def simulate(u: pd.DataFrame, renew_year: np.ndarray, years: int = HORIZON) -> pd.DataFrame:
    """Expected breaks and customer outages per year, given each candidate's renewal year (-1: never).

    A segment renewed in year ``t`` has its new-pipe rate from year ``t + 1``.
    """
    r = rates(u, years)
    t = np.arange(years)[None, :]
    done = (renew_year[:, None] >= 0) & (t > renew_year[:, None])
    r = np.where(done, u["new_rate"].to_numpy()[:, None], r)
    k = u["customers_per_break"].to_numpy()[:, None]
    return pd.DataFrame({"breaks": r.sum(axis=0), "customer_outages": (r * k).sum(axis=0),
                         "km_renewed": [u["km"].to_numpy()[(renew_year >= 0) & (renew_year <= y)].sum()
                                        for y in range(years)]},
                        index=pd.RangeIndex(years, name="year"))


def _benefit(u: pd.DataFrame, years: int, objective: str) -> np.ndarray:
    """Benefit of renewing each candidate in each year: breaks (or outages) avoided to the horizon."""
    r = rates(u, years)
    gain = np.clip(r - u["new_rate"].to_numpy()[:, None], 0, None)
    if objective == "customer_outages":
        gain = gain * u["customers_per_break"].to_numpy()[:, None]
    # Renewing in year t helps from t + 1 on: sum of gains over t+1..years-1.
    tail = np.cumsum(gain[:, ::-1], axis=1)[:, ::-1]
    return np.hstack([tail[:, 1:], np.zeros((len(u), 1))])


def round_sig(x, digits: int = 10) -> np.ndarray:
    """Round to ``digits`` significant figures, so last-bit differences between platforms do not
    reorder candidates whose priorities are equal in every meaningful digit."""
    x = np.asarray(x, dtype=float)
    finite = np.isfinite(x) & (x != 0)
    mag = np.floor(np.log10(np.abs(np.where(finite, x, 1.0))))
    scale = 10.0 ** (digits - 1 - mag)
    return np.where(finite, np.round(x * scale) / scale, x)


def greedy_plan(u: pd.DataFrame, strategy: str, budget: float, years: int = HORIZON) -> np.ndarray:
    """Renewal year per candidate, filling each year's budget in the strategy's priority order."""
    plan = np.full(len(u), -1)
    ok = u["renewable"].to_numpy() & (u["cost"].to_numpy() > 0)
    cost = u["cost"].to_numpy()
    r = rates(u, years)
    for t in range(years):
        if strategy == "oldest":
            key = -np.nan_to_num(u["installed"].to_numpy(), nan=9999)
        elif strategy == "past breaks":
            key = u["past_breaks"].to_numpy() / u["km"].clip(lower=0.05).to_numpy()
        elif strategy == "likelihood":
            key = r[:, t] / u["km"].clip(lower=0.05).to_numpy()
        elif strategy == "risk":
            key = (r[:, t] - u["new_rate"].to_numpy()) * u["customers_per_break"].to_numpy() / cost.clip(min=1)
        else:
            raise ValueError(strategy)
        left = budget
        for j in np.argsort(-round_sig(key), kind="stable"):  # ties: road segment order
            if plan[j] >= 0 or not ok[j]:
                continue
            if cost[j] <= left:
                plan[j] = t
                left -= cost[j]
            if left < cost[ok].min():
                break
    return plan


def first_years(u: pd.DataFrame, budgets, years: int) -> pd.DataFrame:
    """Every strategy's plan for its first ``years`` at every budget: candidate row and renewal year.

    Built where the exact customer counts are available, so the published map can show the risk
    rule's plan without publishing the counts it ranks on.
    """
    rows = [(strategy, b / 1e6, j, y) for strategy in STRATEGIES for b in budgets if b > 0
            for j, y in enumerate(greedy_plan(u, strategy, b, years)) if y >= 0]
    return pd.DataFrame(rows, columns=["strategy", "budget_m", "candidate", "year"])


def calibration(u: pd.DataFrame, breaks: pd.DataFrame, last_year: int, years: int = 5) -> float:
    """Ratio of breaks per year actually recorded on today's pipes over the last full ``years`` to the model's rate."""
    b = breaks[breaks["pipe_id"].notna() & breaks["date"].dt.year.between(last_year - years + 1, last_year)]
    return float(len(b) / years / u["rate"].sum())


def year_spread(breaks: pd.DataFrame, first: int, last: int) -> float:
    """Coefficient of variation of the year-to-year factor, beyond Poisson noise, in yearly break counts."""
    n = breaks["date"].dt.year.value_counts().reindex(range(first, last + 1), fill_value=0)
    return float(np.sqrt(max(n.var() - n.mean(), 0)) / n.mean())


def exceed_probability(expected_breaks: np.ndarray, network_km: float, cv: float, target: float = TARGET_PER_100KM,
                       draws: int = 20000, seed: int = 0) -> np.ndarray:
    """Chance, for each year, that recorded breaks per 100 km come out above ``target``."""
    rng = np.random.default_rng(seed)
    shape = 1 / cv**2
    factor = rng.gamma(shape, 1 / shape, size=(draws, 1))
    counts = rng.poisson(np.asarray(expected_breaks)[None, :] * factor)
    return (counts / network_km * 100 > target).mean(axis=0)


def plan_benefit(u: pd.DataFrame, plan: np.ndarray, years: int = HORIZON, objective: str = "breaks") -> float:
    ben = _benefit(u, years, objective)
    j = np.flatnonzero(plan >= 0)
    return float(ben[j, plan[j]].sum())


def lp_bound(u: pd.DataFrame, budget: float, years: int = HORIZON, objective: str = "breaks") -> float:
    """Upper bound on breaks (or outages) avoided by any plan: the LP relaxation of the renewal program.

    Every candidate is offered, so the bound covers plans a priority rule would never make.
    """
    ben = _benefit(u, years, objective)
    cost = u["cost"].to_numpy()
    ok = np.flatnonzero(u["renewable"].to_numpy() & (cost > 0) & (ben[:, 0] > 0))
    n, T = len(ok), years - 1
    rows = np.r_[np.repeat(np.arange(n), T), n + np.tile(np.arange(T), n)]
    cols = np.r_[np.arange(n * T), np.arange(n * T)]
    vals = np.r_[np.ones(n * T), np.repeat(cost[ok] / 1e6, T)]
    A = coo_matrix((vals, (rows, cols)), shape=(n + T, n * T)).tocsr()
    res = milp(-ben[ok, :T].ravel(), constraints=LinearConstraint(A, -np.inf, np.r_[np.ones(n), np.full(T, budget / 1e6)]),
               integrality=np.zeros(n * T), bounds=Bounds(0, 1))
    return float(-res.fun)


def _weighted_median(x: pd.Series, w: pd.Series) -> float:
    order = np.argsort(x.to_numpy(), kind="stable")
    cum = np.cumsum(w.to_numpy()[order])
    return float(x.to_numpy()[order][np.searchsorted(cum, cum[-1] / 2)])


# Each assumption pushed both ways: (label, change to the candidates, factor on the year-to-year spread).
SENSITIVITY = (
    ("as published", lambda u: u, 1.0),
    ("break rates grow half as fast", lambda u: u.assign(growth=u["growth"] * 0.5), 1.0),
    ("break rates grow 1.5 times as fast", lambda u: u.assign(growth=u["growth"] * 1.5), 1.0),
    ("one growth rate for every material", lambda u: u.assign(growth=_weighted_median(u["growth"], u["km"])), 1.0),
    ("renewal costs 30% less", lambda u: u.assign(cost=u["cost"] * 0.7), 1.0),
    ("renewal costs 30% more", lambda u: u.assign(cost=u["cost"] * 1.3), 1.0),
    ("starting break rates 20% lower", lambda u: u.assign(rate=u["rate"] * 0.8), 1.0),
    ("starting break rates 20% higher", lambda u: u.assign(rate=u["rate"] * 1.2), 1.0),
    ("renewed mains break 3 times the new-PVC rate", lambda u: u.assign(new_rate=u["new_rate"] * 3), 1.0),
    ("year-to-year swings 1.5 times wider", lambda u: u, 1.5),
)
# Scoring plans on the model's own rates grades the model against itself, and random errors around
# those rates average out over hundreds of segments. The fair test is a systematic error: worlds where
# age matters more than the model thinks. Each segment's true rate per km is a mix of the model's and
# the model's rates reassigned by age (the oldest segment gets the highest), rescaled so the network's
# total is unchanged; at weight 1, oldest-first is right by construction.
AGE_WORLDS = (("true risk half the model's, half by age", 0.5), ("true risk follows age alone", 1.0))


def _age_world(u: pd.DataFrame, weight: float) -> pd.DataFrame:
    per_km = (u["rate"] / u["km"].clip(lower=0.05)).to_numpy()
    by_age = np.empty_like(per_km)
    oldest_first = np.argsort(np.nan_to_num(u["installed"].to_numpy(), nan=9999), kind="stable")
    by_age[oldest_first] = np.sort(per_km)[::-1]
    rate = ((1 - weight) * per_km + weight * by_age) * u["km"].clip(lower=0.05).to_numpy()
    return u.assign(rate=rate * u["rate"].sum() / rate.sum())  # same network total as the model


def sensitivity(u: pd.DataFrame, budget: float, network_km: float, cv: float, years: int = HORIZON) -> pd.DataFrame:
    """The renewal comparison at one budget, rerun with each assumption in SENSITIVITY changed."""
    cases = [(label, budget_curve(change(u.copy()), [budget], network_km, cv * f, years))
             for label, change, f in SENSITIVITY]
    for label, weight in AGE_WORLDS:
        cases.append((label, budget_curve(u, [budget], network_km, cv, years, truth=_age_world(u, weight))))
    rows = []
    for label, c in cases:
        c = c.set_index("strategy")
        old, lik, risk = c.loc["oldest"], c.loc["likelihood"], c.loc["risk"]
        rows.append({"assumption": label, "breaks_oldest": old["breaks"], "breaks_model": lik["breaks"],
                     "fewer_breaks": 1 - lik["breaks"] / old["breaks"],
                     "fewer_outages_risk": 1 - risk["customer_outages"] / lik["customer_outages"],
                     "more_breaks_risk": risk["breaks"] / lik["breaks"] - 1,
                     "miss_target_oldest": old["chance_over_target"], "miss_target_model": lik["chance_over_target"]})
    return pd.DataFrame(rows)


def budget_curve(u: pd.DataFrame, budgets, network_km: float, cv: float, years: int = HORIZON,
                 truth: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every strategy at every budget: breaks and outages to the horizon, and the yearly chance of missing the target.

    Plans are made from ``u``; with ``truth``, they are scored on its rates instead, as when the model's rates
    are wrong.
    """
    rows = []
    for b in budgets:
        for s in STRATEGIES:
            plan = greedy_plan(u, s, b, years) if b > 0 else np.full(len(u), -1)
            p = simulate(u if truth is None else truth, plan, years)
            ex = exceed_probability(p["breaks"].to_numpy(), network_km, cv)
            rows.append({"budget_m": b / 1e6, "strategy": s, "breaks": p["breaks"].sum(),
                         "customer_outages": p["customer_outages"].sum(), "km_renewed": p["km_renewed"].iloc[-1],
                         "per_100km_final": p["breaks"].iloc[-1] / network_km * 100,
                         "chance_over_target": ex[1:].mean(), "chance_over_target_final": ex[-1]})
    return pd.DataFrame(rows)
