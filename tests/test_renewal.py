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


def test_ties_that_differ_only_in_the_last_bits_go_in_segment_order():
    """Two mains laid the same year can average to 1965.0 and 1965.0000000000002 depending on how
    numpy summed their lengths; the plan must not depend on which."""
    u = units().assign(installed=[1960.0, 1960.0, 1990.0, 1950.0], cost=[1e6, 1e6, 1e6, 1e6])
    noisy = u.assign(installed=[1960.0 + 2e-13, 1960.0, 1990.0, 1950.0])
    for frame in (u, noisy):
        assert R.greedy_plan(frame, "oldest", 1e6, 1).tolist() == [0, -1, -1, -1]


def test_round_sig_keeps_small_keys_and_settles_noise():
    x = np.array([3.2e-7, 3.2e-7 * (1 + 1e-14), 0.0, np.nan, -2.5])
    r = R.round_sig(x)
    assert r[0] == r[1] and r[0] == pytest.approx(3.2e-7)
    assert r[2] == 0 and np.isnan(r[3]) and r[4] == -2.5
    assert R.round_sig([1.0, 1.0 + 1e-6])[0] != R.round_sig([1.0, 1.0 + 1e-6])[1]


def test_sensitivity_reruns_every_case_and_age_worlds_keep_the_total():
    u = units()
    sens = R.sensitivity(u, 2e6, network_km=5.0, cv=0.1, years=5)
    assert len(sens) == len(R.SENSITIVITY) + len(R.AGE_WORLDS)
    assert sens["fewer_breaks"].notna().all()
    for _, w in R.AGE_WORLDS:
        assert R._age_world(u, w)["rate"].sum() == pytest.approx(u["rate"].sum())
    aged = R._age_world(u, 1.0)
    per_km = aged["rate"] / aged["km"]
    assert per_km.idxmax() == u["installed"].idxmin()  # oldest segment carries the highest rate


def test_plans_can_be_scored_on_rates_they_did_not_see():
    u = units()
    truth = u.assign(rate=u["rate"] * 2)
    a = R.budget_curve(u, [1e6], 5.0, 0.1, years=3).set_index("strategy")
    b = R.budget_curve(u, [1e6], 5.0, 0.1, years=3, truth=truth).set_index("strategy")
    assert (b["breaks"] > a["breaks"]).all()
