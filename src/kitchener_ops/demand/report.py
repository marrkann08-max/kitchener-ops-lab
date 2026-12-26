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
from .series import daily_counts, hourly_counts
from .staffing import ServiceTarget, hourly_profile, week_plan

TEST_START = "2024-01-01"
WARMUP_START = "2023-07-03"  # forecasts from here give the interval calibration six months of history
RUNS = {  # label: (horizon, use weather)
    "next day": (1, False),
    "next day + weather": (1, True),
    "week ahead": (7, False),
}
FORECASTS = {
    "seasonal_naive": "Same weekday last week",
    "same_weekday_mean": "Mean of last 4 same weekdays",
    "mean": "Gradient boosting",
}


def score_table(bt: pd.DataFrame) -> pd.DataFrame:
    normal = ~bt["low_day"]
    rows = {}
    for col, label in FORECASTS.items():
        a = point_scores(bt["actual"], bt[col])
        n = point_scores(bt.loc[normal, "actual"], bt.loc[normal, col])
        weekly = bt[["actual", col]].resample("W-SUN").sum()
        w = point_scores(weekly["actual"], weekly[col])
        rows[label] = {
            "WAPE": a["wape"], "WAPE normal days": n["wape"], "MAE": a["mae"], "bias": a["bias"], "weekly WAPE": w["wape"],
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


def build_report(requests: pd.DataFrame, weather: pd.DataFrame, log: Callable[[str], None] = print) -> tuple[str, dict]:
    y = daily_counts(requests)["requests"]
    results = {}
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

    target = ServiceTarget()
    last_week = nd.index[-1].normalize() - pd.Timedelta(days=6)
    hourly = hourly_counts(requests)["requests"]
    profile = hourly_profile(hourly[hourly.index < last_week])
    plan = week_plan(nd.loc[nd.index >= last_week, "mean"], profile, target)
    plan_lines = [
        f"| {d.date()} {d.day_name()[:3]} | {r.forecast:.0f} | {r['peak contacts/hour']:.1f} | {r['peak on phones']} "
        f"| {r.staff} | {r['shift starts']} |"
        for d, r in plan.iterrows()
    ]
    bias = point_scores(nd["actual"], nd["mean"])["bias"]

    miss = nd.assign(err=nd["mean"] - nd["actual"]).reindex((nd["mean"] - nd["actual"]).abs().nlargest(8).index)
    miss_lines = [
        f"| {d.date()} | {d.day_name()[:3]} | {r.actual:.0f} | {r['mean']:.0f} | {r.lo:.0f}–{r.hi:.0f} "
        f"| {'yes' if r.low_day else ''} |"
        for d, r in miss.iterrows()
    ]

    out = [
        "# Contact centre demand forecast",
        "",
        f"Generated {dt.date.today().isoformat()} by `kops forecast`. Backtest period {nd.index[0].date()} to "
        f"{nd.index[-1].date()} ({test_days} days), model refit every Monday on all earlier data.",
        "",
        "## What is being forecast",
        "",
        "Service requests logged by the City of Kitchener contact centre per day. These are requests "
        "staff recorded, not calls offered, so they measure the workload that reached the system.",
        "",
        "- `CREATE_DATE` is published with a UTC label but holds Kitchener wall-clock time: raw values "
        "peak 9am to 4pm and the peak does not move when daylight saving time changes. The label is dropped, not converted.",
        f"- Weekdays averaged {per_year[first_year]:.0f} requests in {first_year} and {per_year[test_year]:.0f} "
        f"in {test_year}, the first test year.",
        f"- {flagged} of the {test_days} test days are ordinary weekdays where logging fell below 40% of the "
        "previous four same weekdays"
        + (f" (median {lows.median():.0f} requests). They look like closures or reduced service, which a real "
           "schedule would know about in advance, so results are also shown without them." if flagged else "."),
        "",
        "## Accuracy",
        "",
        "WAPE is the total absolute error as a share of total requests. Bias below zero means the forecast is too low.",
        "",
    ]
    for label, bt in results.items():
        h, wx = RUNS[label]
        out += [f"### {label.capitalize()} ({h}-day horizon{', observed weather' if wx else ''})", "",
                fmt_table(score_table(bt), pct_cols=("WAPE", "WAPE normal days", "bias", "weekly WAPE"), dec_cols=("MAE",)), ""]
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
        "The last backtest week turned into a staffing plan. Each day's forecast is spread over the hours using "
        "the weekday's hourly pattern from the 12 weeks before, Erlang C gives the agents needed on the phones each "
        "hour, shrinkage turns that into staff to schedule, and an integer program picks the fewest "
        "8-hour shifts that cover every hour.",
        "",
        f"Assumptions, since the open data has no call or staffing figures: open 8:00 to 17:00, "
        f"{target.handle_minutes:g} minutes handle time, {target.service_level:.0%} of contacts answered within "
        f"{target.answer_within_s:g} seconds, {target.shrinkage:.0%} shrinkage, {target.contacts_per_request:g} "
        "contact per logged request.",
        "",
        "| day | forecast requests | peak contacts/hour | peak agents on phones | staff | shift starts |",
        "|---|---:|---:|---:|---:|---|",
        *plan_lines,
        "",
        "## Limitations",
        "",
        f"- The public extract ends on {y.index[-1].date()}, so the model cannot be checked against later demand.",
        "- Snowstorms and one-off surges drive the biggest misses (see the table above). "
        "Daily weather totals do not capture them well; storm warnings or hourly snowfall might.",
        (f"- The next-day forecast is close to unbiased ({bias:+.1%}) over the test period, but demand moved a "
         "lot between years, so the level needs watching after any service change." if abs(bias) < 0.02 else
         f"- The next-day forecast is {abs(bias):.0%} too {'low' if bias < 0 else 'high'} on average."),
        "- Staffing numbers depend entirely on the assumptions above and are a method demonstration, not a roster.",
        "",
    ]
    return "\n".join(out), results


def write_report(path: Path = Path("reports/demand-forecast.md"), log: Callable[[str], None] = print) -> Path:
    text, results = build_report(store.load("contact_centre_requests"), store.load("weather_daily"), log=log)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_tables({"demand_next_day": results["next day"].drop(columns="origin").rename_axis("date")}, path.parent / "data")
    return path
