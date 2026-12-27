import numpy as np
import pandas as pd
import pytest

from kitchener_ops.risk import renewal as R


def units():
    """Three renewable segments and one Region segment; costs are $1M per km."""
    return pd.DataFrame({
        "segment": ["a", "b", "c", "r"], "renewable": [True, True, True, False],
        "km": [1.0, 1.0, 2.0, 1.0], "rate": [2.0, 0.5, 1.0, 1.0], "growth": [0.0, 0.10, 0.0, 0.0],
        "customers_per_break": [10.0, 100.0, 5.0, 1.0], "past_breaks": [3, 9, 1, 0],
        "installed": [1960.0, 1990.0, 1920.0, 1950.0], "pipes": [1, 1, 2, 1],
        "cost": [1e6, 1e6, 2e6, 1e6], "new_rate": [0.01, 0.01, 0.02, 0.01],
    })


def test_rates_grow_and_renewal_drops_them():
    u = units()
    r = R.rates(u, 3)
    assert r[1].tolist() == pytest.approx([0.5, 0.55, 0.605])
    plan = np.array([0, -1, -1, -1])
    p = R.simulate(u, plan, 3)
    # Segment a is renewed in year 0, so from year 1 its rate is the new-pipe rate.
    assert p.loc[0, "breaks"] == pytest.approx(2.0 + 0.5 + 1.0 + 1.0)
    assert p.loc[1, "breaks"] == pytest.approx(0.01 + 0.55 + 1.0 + 1.0)
    assert p.loc[1, "customer_outages"] == pytest.approx(0.01 * 10 + 0.55 * 100 + 5 + 1)
    assert p["km_renewed"].tolist() == [1.0, 1.0, 1.0]


def test_strategies_follow_their_own_priority():
    u = units()
    first = {s: int(np.flatnonzero(R.greedy_plan(u, s, 1e6, 1) == 0)[0]) for s in R.STRATEGIES if s != "oldest"}
    assert first == {"past breaks": 1, "likelihood": 0, "risk": 1}
    oldest = R.greedy_plan(u, "oldest", 2e6, 1)
    assert oldest[2] == 0 and oldest[3] == -1  # oldest renewable first; Region mains never


def test_budget_is_respected_every_year():
    u = units()
    plan = R.greedy_plan(u, "likelihood", 1.5e6, 4)
    for t in range(4):
        assert u["cost"][plan == t].sum() <= 1.5e6


def test_lp_bound_is_at_least_any_plan():
    u = units()
    for s in R.STRATEGIES:
        plan = R.greedy_plan(u, s, 1e6, 5)
        assert R.plan_benefit(u, plan, 5) <= R.lp_bound(u, 1e6, 5) + 1e-9


def test_exceed_probability_is_monotone_in_the_rate():
    p = R.exceed_probability(np.array([50.0, 90.0, 130.0]), network_km=1000, cv=0.3)
    assert p[0] < p[1] < p[2]
    assert p[0] < 0.05 and p[2] > 0.8  # 50 needs a year factor of 1.8 (about 2%), 130 only 0.69 (about 84%)


def test_year_spread_is_zero_for_poisson_counts():
    rng = np.random.default_rng(1)
    dates = [pd.Timestamp(f"{y}-06-01") for y in range(1990, 2030) for _ in range(rng.poisson(200))]
    assert R.year_spread(pd.DataFrame({"date": dates}), 1990, 2029) < 0.05
