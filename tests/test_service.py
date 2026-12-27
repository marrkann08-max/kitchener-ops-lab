import math

import pandas as pd
import pytest

from kitchener_ops.demand.service import OPEN_HOURS, daily_staffing, implied_agents, mean_wait


def test_mean_wait_falls_with_more_agents():
    waits = [mean_wait(n, 2.0, 120) for n in range(3, 8)]
    assert waits == sorted(waits, reverse=True)
    assert math.isinf(mean_wait(2, 2.0, 120))


@pytest.mark.parametrize("agents", [3, 5, 9])
def test_implied_agents_inverts_erlang_c(agents):
    calls, handle = 600, 150
    load = calls * handle / (OPEN_HOURS * 3600)
    wait = mean_wait(agents, load, handle)
    assert implied_agents(calls, handle, wait) == agents


def test_implied_agents_handles_bad_input():
    assert implied_agents(0, 120, 10) is None
    assert implied_agents(100, float("nan"), 10) is None


def test_daily_staffing_skips_weekends_and_reports_a_gap():
    phone = pd.DataFrame({
        "date": pd.date_range("2023-01-02", periods=7), "calls_presented": 300.0, "avg_handle_s": 130.0,
        "avg_answer_s": 60.0, "pct_sl_met_handled": 75.0,
    })
    s = daily_staffing(phone)
    assert len(s) == 5
    assert (s["needed_agents"] >= s["implied_agents"]).all()  # a 60 s wait misses 80% in 30 s
    assert s["service_level"].iloc[0] == 0.75


def test_profile_agents_with_even_shares_match_even_arrivals():
    from kitchener_ops.demand.service import OPEN_HOURS, TARGET, implied_agents, profile_agents
    from kitchener_ops.demand.staffing import ServiceTarget, agents_needed
    for calls, handle, wait in [(430, 120, 20), (520, 150, 70), (300, 130, 5)]:
        implied, needed = profile_agents(calls, handle, wait, [1.0] * int(OPEN_HOURS))
        assert implied == implied_agents(calls, handle, wait)
        assert needed == agents_needed(calls / OPEN_HOURS, ServiceTarget(handle_minutes=handle / 60, **TARGET))


def test_peaked_arrivals_need_more_agents_than_even_ones():
    from kitchener_ops.demand.service import profile_agents
    even = profile_agents(500, 140, 30, [1.0] * 9)
    peaked = profile_agents(500, 140, 30, [0.5, 1, 1.5, 1.5, 1, 1, 1, 1, 0.5])
    assert peaked[1] >= even[1] and peaked[0] >= even[0]
