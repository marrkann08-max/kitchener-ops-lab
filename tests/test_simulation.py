import math

import numpy as np
import pandas as pd
import pytest

from kitchener_ops.demand import simulation as S

DAY = [(0.0, 3600.0 * 9)]


def test_single_agent_queue_by_hand():
    # Calls at 0, 10 and 20 s, each 60 s long, one agent: waits 0, 50 and 100 s.
    t, s = np.array([0.0, 10.0, 20.0]), np.full(3, 60.0)
    res = S.simulate_day(t, s, np.full(3, np.inf), DAY)
    assert res["answer_s"] == pytest.approx(50.0)
    assert res["service_level"] == pytest.approx(1 / 3)
    assert res["abandoned"] == 0


def test_callers_who_hang_up_free_the_queue():
    # Caller 2 gives up after 40 s (needs 50), so caller 3 is answered at 60 s, not 120 s.
    t, s = np.array([0.0, 10.0, 20.0]), np.full(3, 60.0)
    res = S.simulate_day(t, s, np.array([np.inf, 40.0, np.inf]), DAY)
    assert res["abandoned"] == pytest.approx(1 / 3)
    assert res["answer_s"] == pytest.approx((0 + 40) / 2)
    assert res["abandoned_early"] == 0  # hung up after 40 s, past the 30 s threshold


def test_agents_leave_at_shift_end():
    # The second agent works only the first hour; a call after that waits for the first agent.
    agents = [(0.0, 9 * 3600.0), (0.0, 3600.0)]
    t, s = np.array([4000.0, 4001.0]), np.array([600.0, 600.0])
    res = S.simulate_day(t, s, np.full(2, np.inf), agents)
    assert res["answer_s"] == pytest.approx((0 + 599) / 2)


def test_shifts_cover_the_busiest_hours_first():
    shares = [1, 5, 9, 4, 1]
    crew = S.shifts(12, shares)  # 2 all day (10 agent-hours) + 2 single busiest hours
    assert crew.count((0.0, 5 * 3600.0)) == 2
    assert sorted(c for c in crew if c != (0.0, 5 * 3600.0)) == [(3600.0, 7200.0), (7200.0, 10800.0)]


def test_simulated_mm1_matches_theory():
    # M/M/1 with load 0.5 and patient callers: mean wait = rho / (mu - lambda) = 60 s at 60 s service.
    rng = np.random.default_rng(0)
    n = 200_000
    t = np.cumsum(rng.exponential(120.0, n))
    res = S.simulate_day(t, rng.exponential(60.0, n), np.full(n, np.inf), [(0.0, math.inf)])
    assert res["answer_s"] == pytest.approx(60.0, rel=0.05)
    assert res["service_level"] == pytest.approx(1 - 0.5 * math.exp(-(1 / 60 - 1 / 120) * 30), abs=0.01)


def test_fit_day_recovers_the_staffing_it_was_given():
    shares = [1.0] * 9
    truth = S.Day(400, 140.0, shares, q=0.1, cv=1.5, reps=3, seed=7).run(27, patient_s=300.0)
    fit = S.fit_day(400, 140.0, truth["answer_s"], truth["abandoned"], shares, q=0.1, cv=1.5, reps=3, seed=7)
    assert fit["implied_agents"] == pytest.approx(3.0, abs=1 / 9)
    assert fit["patience_s"] == pytest.approx(300.0, rel=0.25)
    assert fit["needed_agents"] >= 1


def test_week_draws_resample_whole_weeks():
    idx = pd.bdate_range("2022-01-03", "2022-12-30")
    week = idx.to_period("W").astype(str)
    level = pd.Series(pd.factorize(week)[0] % 2, index=idx, dtype=float)  # constant within a week
    fit = pd.DataFrame({"gap_agents": level}, index=idx)
    draws = S.week_draws(fit, "gap_agents", n=500)
    assert list(draws.columns) == [2022]
    assert 0.3 < draws[2022].mean() < 0.7 and draws[2022].std() > 0.03


def test_drop_interval_contains_a_clear_drop():
    idx = pd.bdate_range("2021-01-04", "2022-12-30")
    rng = np.random.default_rng(0)
    implied = np.where(idx.year == 2021, 2.7, 2.25) + rng.normal(0, 0.2, len(idx))
    fit = pd.DataFrame({"implied_agents": implied}, index=idx)
    mid, lo, hi = S.drop_interval(fit, 2022)
    assert lo < mid < hi < 0 and mid == pytest.approx(-0.45, abs=0.05)


def test_identifiability_recovers_staffing_without_sharing_random_callers():
    shares = [1.0] * 9
    out = S.identifiability(shares, q=0.1, cv=1.5, calls=400, agent_hours=(27,), patience_s=(300.0,),
                            seeds=(1, 2, 3, 4, 5, 6))
    err = out["fit_agents"] - out["agents"]
    assert len(out) == 6 and abs(err.mean()) < 0.4
    assert {"gap", "fit_gap"} <= set(out.columns)


def test_bias_check_reports_one_row_per_year():
    shares = [1.0] * 9
    days = pd.to_datetime(["2021-03-01", "2021-03-02", "2022-03-01", "2022-03-02"])
    fit = pd.DataFrame({"calls": 300, "handle_s": 130.0, "implied_agents": 3.0, "patience_s": 300.0}, index=days)
    out = S.bias_check(fit, shares, q=0.1, cv=1.5, per_year=2)
    assert list(out.index) == [2021, 2022] and (out["days"] == 2).all()
    assert out["gap_bias"].abs().max() < 1.5


def test_correct_gap_pools_the_bias_and_widens_the_interval():
    years = pd.DataFrame({"gap_agents": [-0.3, 0.1], "gap_lo": [-0.4, 0.0], "gap_hi": [-0.2, 0.2]}, index=[2021, 2022])
    bias = pd.DataFrame({"days": [40, 40], "implied_bias": [0.1, 0.1], "gap_bias": [-0.2, 0.0],
                         "gap_bias_se": [0.05, 0.05]}, index=[2021, 2022])
    out = S.correct_gap(years, bias)
    assert out["gap_bias_pooled"].iat[0] == pytest.approx(-0.1)
    assert out.loc[2022, "gap_corrected"] == pytest.approx(0.2)
    assert out.loc[2022, "gap_corrected_hi"] - out.loc[2022, "gap_corrected"] > 0.1  # wider than the bootstrap alone
