import pandas as pd
import pytest

from kitchener_ops.demand.staffing import (
    ServiceTarget,
    agents_needed,
    erlang_c,
    hourly_profile,
    hourly_requirement,
    plan_shifts,
    service_level,
)


def test_erlang_c_matches_textbook_value():
    # 2 Erlangs offered to 3 agents: P(wait) = 4/9
    assert erlang_c(3, 2.0) == pytest.approx(4 / 9)
    assert erlang_c(2, 2.0) == 1.0
    assert erlang_c(5, 0.0) == 0.0


def test_agents_needed_is_the_smallest_that_meets_the_target():
    t = ServiceTarget(handle_minutes=5, answer_within_s=20, service_level=0.8)
    n = agents_needed(100, t)  # 100 contacts/hour * 5 min = 8.33 Erlangs
    assert service_level(n, 100 * 5 / 60, 300, 20) >= 0.8
    assert service_level(n - 1, 100 * 5 / 60, 300, 20) < 0.8
    assert agents_needed(0, t) == 0


def test_more_demand_never_needs_fewer_agents():
    t = ServiceTarget()
    counts = [agents_needed(c, t) for c in range(0, 200, 5)]
    assert counts == sorted(counts)


def test_hourly_profile_rows_sum_to_one():
    idx = pd.date_range("2024-01-01", periods=24 * 28, freq="h")
    hourly = pd.Series((idx.hour >= 9) & (idx.hour < 17), index=idx).astype(float)
    p = hourly_profile(hourly, weeks=2)
    assert p.sum(axis=1).round(9).eq(1).all()
    assert p.loc[0, 9] == pytest.approx(1 / 8)


def test_requirement_applies_shrinkage():
    profile = pd.DataFrame(0.0, index=range(7), columns=range(24))
    profile[10] = 1.0
    req = hourly_requirement(pd.Series([60.0], index=[pd.Timestamp("2024-01-01")]), profile,
                             ServiceTarget(shrinkage=0.5), open_hours=range(10, 11))
    assert req.loc[0, "scheduled"] == 2 * req.loc[0, "on_phone"]


def test_plan_shifts_covers_every_hour_with_fewest_staff():
    need = pd.Series([2, 3, 3, 4, 4, 3, 2, 2, 1, 1], index=range(8, 18))
    plan = plan_shifts(need, shift_hours=8)
    covered = pd.Series(0, index=need.index)
    for start, n in plan.items():
        covered[(covered.index >= start) & (covered.index < start + 8)] += n
    assert (covered >= need).all()
    assert plan.sum() == 4  # the peak of 4 sets the minimum; starts at 8, 8, 9 and 10 reach every hour


def test_week_plan_has_a_row_per_day_and_staffs_busier_days_more():
    from kitchener_ops.demand.staffing import week_plan

    profile = pd.DataFrame(0.0, index=range(7), columns=range(24))
    profile[list(range(8, 17))] = 1 / 9
    days = pd.date_range("2024-01-01", periods=2)
    plan = week_plan(pd.Series([90.0, 400.0], index=days), profile)
    assert list(plan.index) == list(days)
    assert plan.loc[days[1], "staff"] > plan.loc[days[0], "staff"]
    assert "×08:00" in plan.loc[days[0], "shift starts"]


def test_shift_mix_uses_part_time_shifts_to_cut_paid_hours():
    from kitchener_ops.demand.staffing import plan_shift_mix

    need = pd.Series([3, 3, 3, 3, 3, 3, 3, 3, 3], index=range(8, 17))  # 9 open hours
    full_only = plan_shifts(need, shift_hours=8)
    mix = plan_shift_mix(need, (8, 4))
    covered = {h: sum(c for (n, s), c in mix.items() if s <= h < s + n) for h in need.index}
    assert all(covered[h] >= need[h] for h in need.index)
    paid = sum(n * c for (n, _), c in mix.items())
    assert paid < full_only.sum() * 8  # 6 full shifts = 48 h; 3 full + 3 part-time = 36 h
    assert paid == 36


def test_week_plan_with_part_time_reports_paid_hours():
    from kitchener_ops.demand.staffing import week_plan

    days = pd.date_range("2024-03-04", periods=2)
    profile = pd.DataFrame(1 / 9, index=range(7), columns=range(8, 17))
    full = week_plan(pd.Series([300.0, 300.0], index=days), profile)
    mixed = week_plan(pd.Series([300.0, 300.0], index=days), profile, part_time_hours=4)
    assert (mixed["paid hours"] <= full["paid hours"]).all()
    assert (mixed["paid hours"] >= mixed["needed hours"]).all()
