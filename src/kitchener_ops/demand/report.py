"""Run the demand backtests and write ``reports/demand-forecast.md``."""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from ..data import store
from ..outputs import save_tables
from .metrics import interval_scores, pinball, point_scores
from .model import backtest
from .selection import section as selection_section
from .series import daily_counts, hourly_counts
from .service import OPEN_HOURS, TARGET, daily_calls, daily_staffing, phone_request_shares, sensitivity, yearly
from .simulation import CALIBRATION_END, drop_interval
from .staffing import ServiceTarget, hourly_profile, week_plan

TEST_START = "2024-01-01"
WARMUP_START = "2023-07-03"  # forecasts from here give the interval calibration six months of history
RUNS = {  # label: (horizon, use weather)
    "next day": (1, False),
    "next day + weather": (1, True),
    "week ahead": (7, False),
}
CALLS_TEST_START = "2022-07-01"
CALLS_WARMUP_START = "2022-01-03"
PCT = ("WAPE", "WAPE without low days*", "bias", "weekly WAPE")
CALL_RUNS = {"calls next day": 1, "calls week ahead": 7}
FORECASTS = {
    "seasonal_naive": "Same weekday last week",
    "same_weekday_mean": "Mean of last 4 same weekdays",
    "mean": "Gradient boosting",
}


def score_table(bt: pd.DataFrame) -> pd.DataFrame:
    """Scores for every forecast on the same days: those with an actual and every forecast.

    Weekly WAPE sums only complete weeks (Monday to Sunday, all seven days scored), so a missing
    day never leaves a forecast in a weekly total without its actual.
    """
    cols = ["actual", *FORECASTS]
    bt = bt[bt[cols].notna().all(axis=1)]
    normal = ~bt["low_day"].astype(bool)
    week = bt.index.to_period("W-SUN")
    full = bt.groupby(week)["actual"].transform("size") == 7
    weekly = bt.loc[full, cols].groupby(week[full]).sum()
    rows = {}
    for col, label in FORECASTS.items():
        a = point_scores(bt["actual"], bt[col])
        n = point_scores(bt.loc[normal, "actual"], bt.loc[normal, col])
        w = point_scores(weekly["actual"], weekly[col])
        rows[label] = {
            "WAPE": a["wape"], "WAPE without low days*": n["wape"], "MAE": a["mae"], "bias": a["bias"], "weekly WAPE": w["wape"],
        }
    return pd.DataFrame(rows).T


def fmt_table(df: pd.DataFrame, pct_cols=(), dec_cols=()) -> str:
    cols = list(df.columns)
    lines = ["| | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for idx, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if c in pct_cols:
                cells.append(f"{v:+.1%}" if c == "bias" else f"{v:.1%}")
            elif c in dec_cols:
                cells.append(f"{v:.1f}")
            else:
                cells.append(f"{v:,.0f}" if isinstance(v, (int, float)) else str(v))
        lines.append(f"| {idx} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def change(reduction: float, fmt: str = ".0%") -> str:
    """Describe a relative error reduction in words."""
    if abs(reduction) < 0.0005:
        return "does not change"
    return f"cuts {reduction:{fmt}} off" if reduction > 0 else f"adds {-reduction:{fmt}} to"


def staffing_table(staff: pd.DataFrame) -> pd.DataFrame:
    g = staff.groupby(staff.index.year)
    return pd.DataFrame({
        "weekdays": g.size(), "calls/day": g["calls"].mean(), "implied agents": g["implied_agents"].mean(),
        "needed for 80/30": g["needed_agents"].mean(), "gap": g["gap_agents"].mean(),
        "days short": g["gap_agents"].apply(lambda x: (x > 0).mean()),
        "published service level": g["service_level"].mean(),
    }).rename_axis(None)


def gap_split(by_year: pd.DataFrame, year: int) -> str:
    """Say whether a year's wider staffing gap came from more work, fewer agents, or both."""
    prev = by_year.loc[year - 1]
    cur = by_year.loc[year]
    need, have = cur["needed_agents"] - prev["needed_agents"], cur["implied_agents"] - prev["implied_agents"]
    moves = (f"agents needed went from {prev['needed_agents']:.2f} to {cur['needed_agents']:.2f} and agents implied "
             f"by the wait from {prev['implied_agents']:.2f} to {cur['implied_agents']:.2f}")
    if have < 0 and need <= abs(have) / 4:
        cause = ("The workload barely changed, so the change is on the agent side: the waits are consistent with "
                 "fewer agent-hours on the phones.")
    elif need > 0 and have >= -need / 4:
        cause = "The agents implied by the wait barely changed; more workload explains the gap."
    else:
        cause = "Both sides moved."
    return f"the gap widened most in {year}, when {moves}. {cause}"


def sensitivity_lines(sens: pd.DataFrame, year: int) -> list[str]:
    """One table row per assumption: the gap before and after ``year`` and that year's change on each side."""
    gap = sens["needed"] - sens["implied"]
    rows = []
    for name in sens.index.get_level_values(0).unique():
        s, g = sens.loc[name], gap.loc[name]
        rows.append(f"| {name} | {g[g.index < year].mean():.2f} | {g[g.index >= year].mean():.2f} "
                    f"| {s.loc[year, 'needed'] - s.loc[year - 1, 'needed']:+.2f} "
                    f"| {s.loc[year, 'implied'] - s.loc[year - 1, 'implied']:+.2f} |")
    return [f"| assumption | gap before {year} | gap {year} on | change in needed, {year} | change in implied, {year} |",
            "|---|---:|---:|---:|---:|", *rows]


def simulation_section(cal: pd.DataFrame, sim: pd.DataFrame, erlang_c: pd.DataFrame, jump: int,
                       checks: dict | None = None) -> list[str]:
    """Words for the call-by-call simulation (``kops simulate``), set against the Erlang C reading.

    ``checks`` holds the optional diagnostics: ``drop`` (change in implied agents into ``jump``
    with a 90% interval), ``replication`` and ``identifiability`` tables.
    """
    checks = checks or {}
    best = cal.iloc[0]
    exp = cal[(cal["q"] == 0) & (cal["cv"] == 1.0)]
    sim = sim.set_index("year") if "year" in sim.columns else sim
    ec = erlang_c.assign(gap=erlang_c["needed_agents"] - erlang_c["implied_agents"])
    years = [y for y in sim.index if y in ec.index]
    corrected = "gap_corrected" in sim.columns
    gap = sim["gap_corrected"] if corrected else sim["gap_agents"]

    def cells(y):
        c = f"| {y} | {sim.at[y, 'implied_agents']:.2f} | {sim.at[y, 'needed_agents']:.2f} | {sim.at[y, 'gap_agents']:+.2f} "
        if corrected:
            c += (f"| {sim.at[y, 'gap_corrected']:+.2f} ({sim.at[y, 'gap_corrected_lo']:+.2f} to "
                  f"{sim.at[y, 'gap_corrected_hi']:+.2f}) ")
        return c + f"| {ec.at[y, 'gap']:+.2f} | {sim.at[y, 'service_level']:.0%} | {sim.at[y, 'sim_service_level']:.0%} |"

    head = "| year | implied agents | needed for 80/30 | gap as fitted |"
    rule = "|---|---:|---:|---:|"
    if corrected:
        head, rule = head + " gap corrected for bias (90% interval) |", rule + "---:|"
    head, rule = head + " gap by Erlang C | published service level | simulated |", rule + "---:|---:|---:|"
    drop_sim = sim.at[jump, "implied_agents"] - sim.at[jump - 1, "implied_agents"]
    drop_ec = ec.at[jump, "implied_agents"] - ec.at[jump - 1, "implied_agents"]
    before, after = gap[gap.index < jump].mean(), gap[gap.index >= jump].mean()
    ec_after = ec.loc[[y for y in years if y >= jump], "gap"].mean()
    need_ratio = (ec.loc[years, "needed_agents"] / sim.loc[years, "needed_agents"]).mean() - 1
    test = sim[sim.index > CALIBRATION_END]
    drop = checks.get("drop")
    drop_text = f" (90% interval {drop[1]:+.2f} to {drop[2]:+.2f}, resampling whole weeks)" if drop else ""
    out = [
        "### A call-by-call simulation of the queue",
        "",
        "Erlang C is a formula with three assumptions the published data contradicts: nobody hangs up, calls arrive "
        "evenly, and handle times are exponential. A simulation of every call drops all three (`kops simulate`). "
        "Calls arrive through the day the way phone requests do; handle times keep each day's published mean but can "
        "vary more; a share of callers is very impatient and the rest have a patience solved each day to match the "
        "published abandonment rate; and staffing is counted in agent-hours, with extra agents in the busiest hours. "
        "The agent-hours whose simulated speed of answer matches the published one are the day's implied staffing.",
        "",
        "This is an inverse estimate: it reads the staffing that each day's published wait and abandonment imply. "
        "It does not forecast a day it has not seen, and it has not been checked against real rosters, which are "
        "not published.",
        "",
        f"Two settings were chosen on {CALIBRATION_END - 1}–{CALIBRATION_END} days only, by how well the simulation "
        f"reproduced what it was not fitted to: service level and the share of hang-ups within 30 seconds. The "
        f"best has {best['q']:.0%} of callers very impatient and handle times with a coefficient of variation of "
        f"{best['cv']:g}; the textbook queue (nobody very impatient, exponential handle times) misses service level by "
        f"{exp['service_level_mae'].iat[0] * 100:.1f} points a day against {best['service_level_mae'] * 100:.1f}. On "
        f"{int(test['days'].sum()):,} later weekdays, which played no part in choosing them, it misses the published "
        f"service level by {(test['sim_service_level'] - test['service_level']).abs().mean() * 100:.1f} points a year "
        "on average. Service level is not fitted, but it moves with the wait, which is, so this check tests the shape "
        "of the wait more than the staffing:",
        "",
        head,
        rule,
        *[cells(y) for y in years],
        "",
    ]
    if corrected:
        out += [
            "**Bias.** A real day happens once, and one day's wait is skewed: usually a little below its long-run "
            "average, sometimes far above it. Matching it to a simulated average therefore tends to find too many "
            "agents. To measure this, the fit was run on synthetic days with the calls, handle time, staffing and "
            "patience it found for 40 real days a year, each simulated once and fitted with other random callers. "
            f"It overstates agents by {sim['implied_bias'].mean():.2f} on average and so reads the gap "
            f"{-sim['gap_bias_pooled'].iat[0]:.2f} agents too low (standard error {sim['gap_bias_pooled_se'].iat[0]:.2f}). "
            "The years' own estimates do not differ by more than their noise, so the corrected column subtracts that "
            "one pooled bias. Its interval resamples whole weeks of the real days and adds the bias's own uncertainty.",
            "",
        ]
    rep = checks.get("replication")
    if rep is not None:
        spread = rep.groupby("year")["gap_agents"].agg(lambda v: v.max() - v.min()).max()
        many = rep["run"].iloc[-1]
        out += [
            f"**Random noise.** Each day is fitted with three runs. Refitting every fifth day with other random "
            f"callers, and again with {many}, moves no year's mean gap by more than {spread:.2f} agents.",
            "",
        ]
    ident = checks.get("identifiability")
    if ident is not None:
        err = ident["fit_agents"] - ident["agents"]
        ratio = ident["fit_patience_s"] / ident["patience_s"]
        out += [
            f"**Can staffing and patience be told apart?** On {len(ident)} synthetic days with known staffing (2.2 to "
            f"3.1 agents) and patience (2.5 to 20 minutes), one day's fit lands within {err.abs().quantile(0.9):.2f} "
            f"agents of the truth nine times in ten. Patience is harder to pin down: the middle half of its estimates "
            f"run from {ratio.quantile(0.25):.0%} to {ratio.quantile(0.75):.0%} of the truth, so the table reports "
            "staffing, not patience. Single days are noisy; yearly means of about 250 days are what it reports.",
            "",
        ]
    out += [
        f"The {jump} drop in agent time holds: {drop_sim:+.2f} agents in the simulation{drop_text}, against "
        f"{drop_ec:+.2f} by Erlang C. The size of the shortfall does not. With callers who hang up and uneven calls, "
        f"fewer agents meet the target than Erlang C says (it asks for {need_ratio:.0%} more), so the simulation"
        f"{', after the bias correction,' if corrected else ''} finds a margin of {-before:.2f} agents before {jump} "
        f"and a shortfall of {after:.2f} from {jump} on, against {ec_after:.2f} by Erlang C. That fits the published "
        "service level slipping just below 80%; the Erlang C figures above overstate the shortfall, and the gap the "
        "staffing plan below works from is Erlang C's.",
        "",
    ]
    return out


def calls_section(phone: pd.DataFrame, requests: pd.DataFrame, results: dict, log: Callable[[str], None],
                  simulation: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> list[str]:
    """Forecast the City's own call counts and read the staffing gap out of the queue statistics."""
    calls = daily_calls(phone)
    for label, h in CALL_RUNS.items():
        log(f"backtest: {label}")
        bt = backtest(calls, CALLS_WARMUP_START, horizon=h)
        results[label] = bt[bt.index >= CALLS_TEST_START]
    nd = results["calls next day"]
    iv = interval_scores(nd["actual"], nd["lo"], nd["hi"])
    base = score_table(nd)
    gain = 1 - base.loc["Gradient boosting", "WAPE"] / base["WAPE"].drop("Gradient boosting").min()

    channels = daily_counts(requests, by="CHANNEL")
    years = yearly(phone, channels)
    by_ch = channels.groupby(channels.index.year).sum()
    email = (by_ch["e-mail In"] / by_ch.sum(axis=1)) if "e-mail In" in by_ch else None
    first, last = years.index[0], years.index[-1]
    ratio = years["phone_requests_per_call"].dropna()
    year_lines = [
        f"| {y} | {r.days:.0f} | {r.calls:,.0f} | {r.handle_s:.0f} | {r.answer_s:.0f} | {r.service_level:.1%} "
        f"| {r.abandoned:.1%} | {'–' if pd.isna(r.phone_requests_per_call) else f'{r.phone_requests_per_call:.2f}'} |"
        for y, r in years.iterrows()
    ]
    staff = daily_staffing(phone)
    short = staffing_table(staff)
    corr = staff["needed_agents"].sub(staff["implied_agents"]).corr(staff["service_level"])
    load_corr = staff["load_erlangs"].corr(staff["service_level"])
    pct = ("days short", "published service level")
    results["calls yearly"], results["calls staffing"] = years, short
    by_year = staff.groupby(staff.index.year)[["implied_agents", "needed_agents"]].mean()
    jump = short["gap"].diff().idxmax()
    log("staffing sensitivity")
    sens = sensitivity(phone, phone_request_shares(requests))
    results["calls sensitivity"] = sens
    d_need = sens["needed"].xs(jump, level="year") - sens["needed"].xs(jump - 1, level="year")
    d_have = sens["implied"].xs(jump, level="year") - sens["implied"].xs(jump - 1, level="year")
    agree, n_cases = int(((d_have < 0) & (d_need.abs() < d_have.abs() / 2)).sum()), len(d_need)
    gaps = (sens["needed"] - sens["implied"])[sens.index.get_level_values("year") >= jump].groupby(level=0).mean()
    out = [
        "## Phone calls",
        "",
        f"The City also publishes daily statistics for its main phone queue ({calls.index[0].date()} to "
        f"{calls.index[-1].date()}, {int(calls.isna().sum())} days missing). Calls presented are the demand that "
        "staffing has to meet, so they are the better target. Same model and backtest as for requests below, "
        f"tested from {CALLS_TEST_START} with every Monday a new origin; missing days are left out of training and scoring.",
        "",
    ]
    for label, h in CALL_RUNS.items():
        out += [f"### {label.capitalize()} ({h}-day horizon)", "",
                fmt_table(score_table(results[label]), pct_cols=PCT,
                          dec_cols=("MAE",)), ""]
    out += [
        f"Next-day gradient boosting {change(gain)} daily error against the best baseline. The calibrated 80% "
        f"interval contains {iv['coverage']:.1%} of days (mean width {iv['mean_width']:.0f} calls).",
        "",
        "\\*Leaves out ordinary weekdays below 40% of the previous four same weekdays. The flag uses the day's own "
        "count, so this column is a diagnostic, not a forecast score.",
        "",
        "## What the queue statistics show",
        "",
        "Handle time and speed of answer are call-weighted means; service level is the share of handled calls "
        "answered within 30 seconds, the City's own threshold.",
        "",
        "| year | days | calls | handle (s) | speed of answer (s) | service level | abandoned | phone requests logged per call |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *year_lines,
        "",
        f"- Service level fell from {years.loc[first, 'service_level']:.0%} in {first} to "
        f"{years.loc[last, 'service_level']:.0%} in {last} while average speed of answer went from "
        f"{years.loc[first, 'answer_s']:.0f} to {years.loc[last, 'answer_s']:.0f} seconds.",
        f"- Phone requests logged per call presented went from {ratio.iloc[0]:.2f} in {ratio.index[0]} to "
        f"{ratio.iloc[-1]:.2f} in {ratio.index[-1]}. Calls rose over the same years, so most of the drop in "
        "logged requests is a change in what gets recorded, not in demand. Request counts are a weak proxy for workload.",
        "",
        "### Agents on the phones",
        "",
        "The data has no staffing figures, but Erlang C links calls, handle time and wait. For each weekday, "
        "\"implied agents\" is the whole number of agents whose predicted average wait is closest to the observed one, "
        f"and \"needed\" is the fewest that would answer {TARGET['service_level']:.0%} of calls within "
        f"{TARGET['answer_within_s']:.0f} seconds. Both assume calls spread evenly over {OPEN_HOURS:g} open hours, "
        "so they are daily averages; peak hours need more. The last column is the mean of the City's published "
        "daily percentage, which counts calls slightly differently from the call-weighted figure above.",
        "",
        fmt_table(short, pct_cols=pct, dec_cols=("calls/day", "implied agents", "needed for 80/30", "gap")),
        "",
        f"Over {len(staff):,} weekdays the gap between needed and implied agents correlates {corr:+.2f} with "
        f"service level (offered load alone: {load_corr:+.2f}). Since implied agents come from the observed wait, "
        "this is a consistency check rather than an independent result. What it adds is the split: "
        + gap_split(by_year, jump),
        "",
        "### How much the staffing reading depends on the assumptions",
        "",
        "Each number above rests on an assumption the daily data cannot check. The same calculation was rerun "
        "with calls spread over shorter and longer days, with calls peaked through the day the way weekday phone "
        "requests are (the queue data has no hours), and with load counted from handled calls only:",
        "",
        *sensitivity_lines(sens, jump),
        "",
        f"Under {agree} of {n_cases} assumptions, the {jump} change is mostly on the agent side. The size of the gap "
        f"moves with the assumptions ({gaps.min():.2f} to {gaps.max():.2f} agents from {jump} on), so it is a rough "
        "estimate; the direction is what holds up. What the data cannot separate:",
        "",
        "- **Fewer staff, or the same staff doing other work.** Implied agents measure agent-hours on the phones. "
        + (f"Email's share of logged requests went from {email[jump - 1]:.1%} in {jump - 1} to {email[jump]:.1%} in "
           f"{jump} and {email.iloc[-1]:.1%} by {email.index[-1]}. " if email is not None and jump - 1 in email else "")
        + "Time spent on email, training or leave looks the same in this data as fewer people.",
        "- **Callers who hang up.** Erlang C assumes nobody abandons. With abandonment, the same wait needs fewer "
        "agents, so implied agents are if anything too high, more so in years with more abandonment "
        f"({years['abandoned'].min():.1%} to {years['abandoned'].max():.1%} of calls here).",
        "- **The hourly pattern.** The profile above is borrowed from logged requests. Real call arrivals by "
        "15-minute interval, and the staffing roster for the same days, would settle all three.",
        "",
    ]
    if simulation is not None:
        out += simulation_section(simulation[0], simulation[1], by_year, jump, *simulation[2:])
    return out


def build_report(requests: pd.DataFrame, weather: pd.DataFrame, phone: pd.DataFrame | None = None,
                 log: Callable[[str], None] = print, selection: pd.DataFrame | None = None,
                 simulation: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> tuple[str, dict]:
    y = daily_counts(requests)["requests"]
    results = {}
    calls_out = calls_section(phone, requests, results, log, simulation) if phone is not None else []
    for label, (h, wx) in RUNS.items():
        log(f"backtest: {label}")
        bt = backtest(y, WARMUP_START, horizon=h, daily_weather=weather if wx else None)
        results[label] = bt[bt.index >= TEST_START]

    nd = results["next day"]
    raw_iv = interval_scores(nd["actual"], nd["q10"], nd["q90"])
    iv = interval_scores(nd["actual"], nd["lo"], nd["hi"])
    pin = {q: pinball(nd["actual"], nd[f"q{q}"], q / 100) for q in (10, 90)}
    test_days = len(nd)
    flagged = int(nd["low_day"].sum())
    lows = nd.loc[nd["low_day"], "actual"]
    weekday = y[y.index.day_of_week < 5]
    per_year = weekday.groupby(weekday.index.year).mean()
    first_year, test_year = per_year.index[0], pd.Timestamp(TEST_START).year

    by_dow = nd.assign(err=(nd["mean"] - nd["actual"]).abs()).groupby(nd.index.day_name())
    dow = pd.DataFrame({"mean requests": by_dow["actual"].mean(), "MAE": by_dow["err"].mean()})
    dow["WAPE"] = by_dow["err"].sum() / by_dow["actual"].sum()
    dow = dow.reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])

    if phone is not None:  # plan the last week of call forecasts with the City's own handle time and target
        plan_fc = results["calls next day"]
        last_week = plan_fc.index[-1].normalize() - pd.Timedelta(days=6)
        recent = daily_staffing(phone, weekdays_only=False)
        recent = recent[(recent.index < last_week) & (recent.index >= last_week - pd.Timedelta(weeks=12))]
        handle = (recent["handle_s"] * recent["calls"]).sum() / recent["calls"].sum()
        target = ServiceTarget(handle_minutes=handle / 60, **TARGET)
        timing = requests[requests["CHANNEL"] == "Voice In"] if "CHANNEL" in requests else requests
        unit, source = "calls", (
            f"the City's phone queue: {handle:.0f} seconds handle time (call-weighted mean of the 12 weeks before), "
            f"{target.service_level:.0%} of calls answered within {target.answer_within_s:g} seconds. Calls are spread "
            "over the hours using the timing of phone requests, since the queue data is daily only. Still assumed: open "
            f"8:00 to 17:00 and {target.shrinkage:.0%} shrinkage")
    else:
        plan_fc, target, timing, unit = nd, ServiceTarget(), requests, "requests"
        last_week = plan_fc.index[-1].normalize() - pd.Timedelta(days=6)
        source = (
            f"assumed, since no call figures were given: open 8:00 to 17:00, {target.handle_minutes:g} minutes handle "
            f"time, {target.service_level:.0%} of contacts answered within {target.answer_within_s:g} seconds, "
            f"{target.shrinkage:.0%} shrinkage, {target.contacts_per_request:g} contact per logged request")
    hourly = hourly_counts(timing)["requests"]
    profile = hourly_profile(hourly[hourly.index < last_week])
    week = plan_fc.loc[plan_fc.index >= last_week, "mean"]
    plan = week_plan(week, profile, target, part_time_hours=4 if phone is not None else None)
    full_only = week_plan(week, profile, target)
    plan_lines = [
        f"| {d.date()} {d.day_name()[:3]} | {r.forecast:.0f} | {r['peak contacts/hour']:.1f} | {r['peak on phones']} "
        f"| {r.staff} | {r['needed hours']} | {r['paid hours']} | {r['shift starts']} |"
        for d, r in plan.iterrows()
    ]
    saved = 1 - plan["paid hours"].sum() / full_only["paid hours"].sum()
    idle = 1 - plan["needed hours"].sum() / plan["paid hours"].sum()
    bias = point_scores(nd["actual"], nd["mean"])["bias"]

    miss = nd.assign(err=nd["mean"] - nd["actual"]).reindex((nd["mean"] - nd["actual"]).abs().nlargest(8).index)
    miss_lines = [
        f"| {d.date()} | {d.day_name()[:3]} | {r.actual:.0f} | {r['mean']:.0f} | {r.lo:.0f}–{r.hi:.0f} "
        f"| {'yes' if r.low_day else ''} |"
        for d, r in miss.iterrows()
    ]

    out = [
        "# Contact centre demand forecast and staffing",
        "",
        f"Generated {dt.date.today().isoformat()} by `kops forecast`. Backtest period {nd.index[0].date()} to "
        f"{nd.index[-1].date()} ({test_days} days), model refit every Monday on all earlier data.",
        "",
        *calls_out,
        "## Logged service requests",
        "",
        "Service requests logged by the City of Kitchener contact centre per day. These are requests "
        "staff recorded, not calls offered, so they measure the workload that reached the system.",
        "",
        "- `CREATE_DATE` is published with a UTC label but holds Kitchener wall-clock time: raw values "
        "peak 9am to 4pm and the peak does not move when daylight saving time changes. The label is dropped, not converted.",
        f"- Weekdays averaged {per_year[first_year]:.0f} requests in {first_year} and {per_year[test_year]:.0f} "
        f"in {test_year}, the first test year."
        + (" Part of that drop is recording, not demand (see requests logged per call above)." if phone is not None else ""),
        f"- {flagged} of the {test_days} test days are ordinary weekdays where logging fell below 40% of the "
        "previous four same weekdays"
        + (f" (median {lows.median():.0f} requests). They look like closures or reduced service. Results are also "
           "shown without them (*), but the flag uses each day's own count, so that column is a diagnostic: a "
           "real forecast would only know about a closure if it was announced." if flagged else "."),
        "",
        "## Accuracy",
        "",
        "WAPE is the total absolute error as a share of total requests. Bias below zero means the forecast is too low.",
        "",
    ]
    for label, (h, wx) in RUNS.items():
        bt = results[label]
        out += [f"### {label.capitalize()} ({h}-day horizon{', observed weather' if wx else ''})", "",
                fmt_table(score_table(bt), pct_cols=PCT, dec_cols=("MAE",)), ""]
    base = score_table(nd)
    gain = 1 - base.loc["Gradient boosting", "WAPE"] / base["WAPE"].drop("Gradient boosting").min()
    with_weather = score_table(results["next day + weather"]).loc["Gradient boosting", "WAPE"]
    wx_gain = 1 - with_weather / base.loc["Gradient boosting", "WAPE"]
    out += [
        f"Next-day gradient boosting {change(gain)} daily error against the best baseline. Adding observed "
        f"weather, an upper bound on what a weather forecast could add, {change(wx_gain, '.1%')} it.",
        "",
        "### Prediction interval (next day)",
        "",
        f"An 80% interval should contain 80% of days. The raw 10% and 90% quantile models contain "
        f"{raw_iv['coverage']:.1%} (mean width {raw_iv['mean_width']:.0f} requests; pinball loss {pin[10]:.1f} and "
        f"{pin[90]:.1f}). After conformal calibration on the previous 26 weeks of out-of-sample errors, the interval "
        f"contains {iv['coverage']:.1%} with a mean width of {iv['mean_width']:.0f} requests.",
        "",
        "### By day of week (next day)",
        "",
        fmt_table(dow, pct_cols=("WAPE",), dec_cols=("MAE",)),
        "",
        "### Largest misses (next day)",
        "",
        "| date | day | actual | forecast | 80% interval | low day |",
        "|---|---|---:|---:|---:|---|",
        *miss_lines,
        "",
        "## From forecast to staff",
        "",
        f"The last backtest week of {unit} turned into a staffing plan. Each day's forecast is spread over the hours using "
        "the weekday's hourly pattern from the 12 weeks before, Erlang C gives the agents needed on the phones each "
        "hour, shrinkage turns that into staff to schedule, and an integer program picks the shifts that cover "
        + ("every hour with the fewest paid hours, mixing 8-hour and 4-hour shifts." if phone is not None
           else "every hour with the fewest 8-hour shifts."),
        "",
        f"Inputs from {source}." if phone is not None else f"Inputs {source}.",
        "",
        f"| day | forecast {unit} | peak contacts/hour | peak agents on phones | staff | staff-hours needed "
        "| paid hours | shift starts |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
        *plan_lines,
        "",
        f"A 9-hour day cannot be covered by 8-hour shifts without overlap, so full shifts alone pay for "
        f"{full_only['paid hours'].sum():,} hours this week."
        + (f" Allowing 4-hour shifts cuts that by {saved:.0%}, leaving {idle:.0%} of paid hours above the hourly "
           "requirement." if phone is not None else ""),
        "",
        "## Limitations",
        "",
        f"- The public extract ends on {y.index[-1].date()}, so the model cannot be checked against later demand.",
        "- Snowstorms and one-off surges drive the biggest misses (see the table above). "
        "Daily weather totals do not capture them well; storm warnings or hourly snowfall might.",
        (f"- The next-day forecast is close to unbiased ({bias:+.1%}) over the test period, but demand moved a "
         "lot between years, so the level needs watching after any service change." if abs(bias) < 0.02 else
         f"- The next-day forecast is {abs(bias):.0%} too {'low' if bias < 0 else 'high'} on average."),
        ("- The staffing plan uses the City's own call volumes and handle time, but shrinkage and opening hours are "
         "assumed, and the queue data has no hourly breakdown." if phone is not None else
         "- Staffing numbers depend entirely on the assumptions above and are a method demonstration, not a roster."),
        *(["- Agent figures are inferred, not observed: the City publishes no staffing data, and Erlang C assumes "
           "patient callers and steady arrivals, while real callers abandon and arrivals peak."] if phone is not None else []),
        "",
    ]
    if selection is not None:
        out += selection_section(selection)
    return "\n".join(out), results


SELECTION = Path("reports/data/demand_config_selection.csv")


def load_simulation(folder: Path) -> tuple | None:
    """The saved ``kops simulate`` tables: calibration, yearly, and a dict of checks if present."""
    files = {k: folder / f"calls_simulation_{k}.csv" for k in
             ("calibration", "yearly", "daily", "replication", "identifiability")}
    if not (files["calibration"].exists() and files["yearly"].exists()):
        return None
    checks = {}
    if files["daily"].exists():
        daily = pd.read_csv(files["daily"], parse_dates=["date"]).set_index("date")
        g = daily.groupby(daily.index.year)["implied_agents"].mean().diff()
        checks["drop"] = drop_interval(daily, int(g.idxmin()))
    for k in ("replication", "identifiability"):
        if files[k].exists():
            checks[k] = pd.read_csv(files[k], index_col=0)
    return pd.read_csv(files["calibration"]), pd.read_csv(files["yearly"]), checks


def write_report(path: Path = Path("reports/demand-forecast.md"), log: Callable[[str], None] = print) -> Path:
    """Write the report; the settings check is included once ``kops select`` has saved its table."""
    selection = pd.read_csv(SELECTION) if SELECTION.exists() else None
    simulation = load_simulation(SELECTION.parent)
    text, results = build_report(store.load("contact_centre_requests"), store.load("weather_daily"),
                                 store.load("phone_queue_metrics"), log=log, selection=selection, simulation=simulation)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_tables({
        "demand_next_day": results["next day"].drop(columns="origin").rename_axis("date"),
        "calls_next_day": results["calls next day"].drop(columns="origin").rename_axis("date"),
        "calls_yearly": results["calls yearly"],
        "calls_staffing": results["calls staffing"].rename_axis("year"),
        "calls_staffing_sensitivity": results["calls sensitivity"],
    }, path.parent / "data")
    return path
