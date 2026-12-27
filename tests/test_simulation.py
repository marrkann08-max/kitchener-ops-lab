import math

import numpy as np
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
