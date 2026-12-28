"""Choose model settings on validation years that come before every test day.

The settings the report uses (shallow regularised trees, plus recent-level lags) were found
while looking at the test period. To check that this did not flatter the scores, each
candidate is backtested the same way on a validation year that ends before the test period
starts, and the one with the lowest validation error is the one that should have been chosen.
"""
from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from .metrics import point_scores
from .model import LAGS, backtest

OLD_LAGS = ["lag_same_weekday", "lag_same_weekday_2", "mean_28d", "mean_91d", "mean_same_weekday_4w"]
DEEP = {"min_samples_leaf": 20, "max_depth": None, "l2_regularization": 0.0}
CONFIGS = {
    "original": (OLD_LAGS, DEEP),
    "+ recent lags": (LAGS, DEEP),
    "+ regularised": (OLD_LAGS, {}),
    "both (used)": (LAGS, {}),
}
USED = "both (used)"
# (validation start, validation end, test start): validation ends before testing starts.
WINDOWS = {
    "requests": ("2023-01-02", "2023-12-31", "2024-01-01"),
    "calls": ("2021-07-05", "2022-06-30", "2022-07-01"),
}


def compare(series: dict[str, pd.Series], horizons=(1, 7), log: Callable[[str], None] = print) -> pd.DataFrame:
    """Validation and test WAPE for every config, series and horizon."""
    rows = []
    for name, y in series.items():
        vstart, vend, tstart = WINDOWS[name]
        for cname, (lags, kw) in CONFIGS.items():
            for h in horizons:
                log(f"selection: {name}, {cname}, {h}-day")
                bt = backtest(y, vstart, horizon=h, lags=lags, **kw)
                v, t = bt[bt.index <= vend], bt[bt.index >= tstart]
                rows.append({"series": name, "config": cname, "horizon": h,
                             "validation_wape": point_scores(v["actual"], v["mean"])["wape"],
                             "test_wape": point_scores(t["actual"], t["mean"])["wape"]})
    return pd.DataFrame(rows)


def tuning_gaps(sel: pd.DataFrame) -> list[float]:
    """Per series and horizon: test WAPE of the validation pick minus the reported config's, in points."""
    gap = []
    for _, g in sel.groupby(["series", "horizon"]):
        g = g.set_index("config")
        gap.append((g.loc[g["validation_wape"].idxmin(), "test_wape"] - g.loc[USED, "test_wape"]) * 100)
    return gap


def section(sel: pd.DataFrame) -> list[str]:
    """Report words: which config validation picks for each run, and what that does to the test score."""
    lines = ["| series | horizon | picked on validation | its test WAPE | used config's test WAPE |",
             "|---|---:|---|---:|---:|"]
    agree = 0
    for (name, h), g in sel.groupby(["series", "horizon"], sort=False):
        g = g.set_index("config")
        pick = g["validation_wape"].idxmin()
        agree += pick == USED
        lines.append(f"| {name} | {h}-day | {pick} | {g.loc[pick, 'test_wape']:.1%} | {g.loc[USED, 'test_wape']:.1%} |")
    n = sel.groupby(["series", "horizon"]).ngroups
    gap = tuning_gaps(sel)
    verdict = (f"Validation picks the settings the report uses in {agree} of {n} runs. Where it picks something else, "
               f"its test error is {min(gap):+.1f} to {max(gap):+.1f} points from the reported one (negative means "
               "the validation pick does better), so tuning on the test period moved the headline scores by at most "
               f"{max(abs(min(gap)), abs(max(gap))):.1f} points either way."
               if agree < n else
               f"Validation picks the settings the report uses in all {n} runs, so the test scores are not flattered "
               "by how the settings were chosen.")
    return [
        "## How the settings were chosen",
        "",
        "The model settings (shallow regularised trees, and the recent-level lags `last_known`, `mean_7d` and "
        "`ratio_7_28`) were tuned while looking at the test period, which can flatter test scores. To check, each "
        "combination was backtested the same way on a validation year that ends before testing starts "
        f"(requests: {WINDOWS['requests'][0]} to {WINDOWS['requests'][1]}; calls: {WINDOWS['calls'][0]} to "
        f"{WINDOWS['calls'][1]}), and the lowest validation error picks the settings:",
        "",
        *lines,
        "",
        verdict,
        "",
    ]
