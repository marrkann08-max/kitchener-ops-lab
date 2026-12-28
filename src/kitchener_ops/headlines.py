"""Headline figures, computed from the saved result tables rather than typed by hand.

The README, the brief and the site quote these numbers in prose. ``kops headlines`` prints
them, and ``tests/test_headlines.py`` fails if a quoted figure no longer matches the tables,
so a rerun that moves a result cannot leave a stale claim behind.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .demand.selection import tuning_gaps
from .outputs import TABLE_DIR

REFERENCE_BUDGET_M = 8.3
JUMP = 2022


def _pct(x: float) -> str:
    return f"{x:.0%}"


def compute(folder: Path = TABLE_DIR) -> dict[str, str]:
    """Each headline as the exact text the documents quote."""
    h = {}

    curve = pd.read_csv(folder / "renewal_budget_curve.csv", index_col=0)
    ref = curve[curve["budget_m"] == REFERENCE_BUDGET_M].set_index("strategy")
    old, lik, risk = ref.loc["oldest"], ref.loc["likelihood"], ref.loc["risk"]
    h["breaks fewer than oldest-first"] = f"{_pct(1 - lik['breaks'] / old['breaks'])} fewer breaks"
    h["breaks, model against oldest-first"] = f"{lik['breaks']:,.0f} against {old['breaks']:,.0f}"
    h["chance a year misses the target"] = (f"from {_pct(old['chance_over_target'])} to "
                                            f"{_pct(lik['chance_over_target'])}")
    h["risk rule trade-off"] = (f"{_pct(1 - risk['customer_outages'] / lik['customer_outages'])} fewer customer outages "
                                f"for {_pct(risk['breaks'] / lik['breaks'] - 1)} more breaks")

    # Call forecast scores, on the same days and complete weeks as the report and the site.
    from .site import demand_data
    calls = demand_data(folder, "calls_next_day")
    model = next(m for m in calls["methods"] if m["method"] == "Gradient boosting")
    h["call forecast error, day and week"] = f"off by {model['wape']:.0%} a day and {calls['weekly_wape']:.0%} a week"
    h["call forecast weekly error"] = f"**{calls['weekly_wape']:.1%}**"
    sens = pd.read_csv(folder / "renewal_sensitivity.csv", index_col=0).set_index("assumption")
    params = sens.drop(index=[a for a in sens.index if a.startswith("true risk")])["fewer_breaks"]
    h["renewal lead across assumptions"] = f"{params.min():.0%} to {params.max():.0%} fewer breaks"
    half = sens.loc[sens.index.str.startswith("true risk half"), "fewer_breaks"].iat[0]
    h["renewal lead if half the risk follows age"] = f"the model's plan still has {half:.0%} fewer breaks"
    eff = pd.read_csv(folder / "risk_glm_effects.csv", index_col=0).set_index("change")["rate_ratio"]
    h["cast iron against PVC"] = f"about {eff['cast iron instead of PVC']:.1f} times as often as PVC"
    bench = pd.read_csv(folder / "risk_benchmark_scores.csv", index_col=0).groupby("model")["capture_10pct"].mean()
    h["readable GLM capture"] = f"readable GLM catches {bench['readable GLM']:.1%}"
    gaps = tuning_gaps(pd.read_csv(folder / "demand_config_selection.csv"))
    h["tuning effect on demand scores"] = f"at most {max(abs(g) for g in gaps):.1f} points"

    sim = pd.read_csv(folder / "calls_simulation_yearly.csv", index_col=0)
    gap = sim["gap_corrected"] if "gap_corrected" in sim else sim["gap_agents"]
    ec = pd.read_csv(folder / "calls_staffing.csv", index_col=0)
    drop = sim.at[JUMP, "implied_agents"] - sim.at[JUMP - 1, "implied_agents"]
    h["simulated drop in agents"] = f"about {abs(drop):.1f} agents"
    h["simulated shortfall since 2022"] = f"about {gap[gap.index >= JUMP].mean():.2f} agents"
    h["simulated margin before 2022"] = f"about {-gap[gap.index < JUMP].mean():.2f}"
    ec_after = ec.loc[ec.index >= JUMP, "gap"].mean()
    h["Erlang C shortfall since 2022"] = f"{ec_after:.2f}"
    h["Erlang C against the simulation"] = f"about {ec_after / gap[gap.index >= JUMP].mean():.1f} times higher"
    h["simulated drop, exact"] = f"\u2212{abs(drop):.2f} agents"
    energy = pd.read_csv(folder / "energy_benchmark.csv", index_col=0)
    ranked = energy[energy["ranked"].astype(bool) & ~energy["check_data"].astype(bool)]
    excess = ranked["excess_gj"].sum()
    share = excess / ranked["site_norm_gj"].sum()
    h["energy above peers"] = f"about {round(excess, -2):,.0f} GJ a year more than it, {share:.0%}"
    return h


def main() -> None:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Windows consoles may lack the minus sign
    for k, v in compute().items():
        print(f"{k:<38} {v}")
