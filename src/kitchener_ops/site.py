"""Build the data file behind the results site (``docs/``) from the saved report tables."""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .demand.metrics import interval_scores, point_scores
from .outputs import TABLE_DIR, load_table

SITE_DIR = Path("docs")
DEMAND_METHODS = {"seasonal_naive": "Same weekday last week", "same_weekday_mean": "Mean of last 4 same weekdays",
                  "mean": "Gradient boosting"}
RISK_METHODS = {"model": "Gradient boosting", "past_breaks": "Past breaks", "age": "Pipe age",
                "city_condition": "City condition score*"}


def _clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return round(v, 4) if isinstance(v, float) else v


def _records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


def demand_data(folder: Path = TABLE_DIR, table: str = "demand_next_day") -> dict:
    bt = load_table(table, folder, index_col="date", parse_dates=["date"])
    # Score only days with the actual and every forecast, as the report does; a week counts only if all 7 remain.
    bt = bt[bt[["actual", *DEMAND_METHODS]].notna().all(axis=1)]
    weekly = bt[["actual", "mean"]].resample("W-MON", label="left", closed="left").sum()
    days = bt.resample("W-MON", label="left", closed="left").size()
    weekly = weekly[days == 7]  # whole weeks only
    methods = []
    for col, label in DEMAND_METHODS.items():
        s = point_scores(bt["actual"], bt[col])
        methods.append({"method": label, "wape": s["wape"], "mae": s["mae"], "bias": s["bias"]})
    iv = interval_scores(bt["actual"], bt["lo"], bt["hi"])
    # Same definition as the report's weekly WAPE: complete Monday-to-Sunday weeks only.
    wk = point_scores(weekly["actual"], weekly["mean"])
    return {
        "start": bt.index[0].date().isoformat(), "end": bt.index[-1].date().isoformat(), "days": len(bt),
        "weekly": _records(weekly.reset_index().rename(columns={"date": "week", "mean": "forecast"}).assign(
            week=lambda d: d["week"].dt.date.astype(str))),
        "methods": methods,
        "coverage": iv["coverage"], "weekly_wape": wk["wape"],
    }


def calls_data(folder: Path = TABLE_DIR) -> dict:
    """Call forecast results plus the yearly queue and staffing tables."""
    out = demand_data(folder, "calls_next_day")
    yearly = load_table("calls_yearly", folder)
    staffing = load_table("calls_staffing", folder)
    sim = load_table("calls_simulation_yearly", folder)[["year", "gap_corrected", "gap_corrected_lo", "gap_corrected_hi"]]
    names = {"implied agents": "implied", "needed for 80/30": "needed",
             "gap_corrected": "sim_gap", "gap_corrected_lo": "sim_lo", "gap_corrected_hi": "sim_hi"}
    out["yearly"] = _records(yearly.merge(staffing[["year", "implied agents", "needed for 80/30", "gap"]], on="year", how="left")
                             .merge(sim, on="year", how="left").rename(columns=names))
    # Defaults and calibration for the staffing planner: the latest year's weekday load, and how many more
    # agents Erlang C asks for than the call-by-call simulation needs, over the years both cover.
    needed = load_table("calls_simulation_yearly", folder).set_index("year")["needed_agents"]
    both = staffing.set_index("year")["needed for 80/30"].dropna().index.intersection(needed.index)
    last = staffing.dropna(subset=["calls/day"]).iloc[-1]
    handle = yearly.set_index("year").loc[int(last["year"]), "handle_s"]
    out["planner"] = {"year": int(last["year"]), "calls_per_day": float(last["calls/day"]), "handle_s": float(handle),
                      "erlang_over_sim": float(staffing.set_index("year").loc[both, "needed for 80/30"].mean()
                                               / needed.loc[both].mean())}
    return out


def risk_data(folder: Path = TABLE_DIR) -> dict:
    curve = load_table("risk_capture_curve", folder, index_col="network_share")
    scores = load_table("risk_scores", folder, index_col=0)
    segs = load_table("risk_segments", folder, index_col="segment").head(10).reset_index()
    paper = load_table("risk_paper_split", folder, index_col=0)
    return {
        "curve": {"share": curve.index.tolist(),
                  "series": [{"key": k, "name": v, "values": curve[k].tolist()} for k, v in RISK_METHODS.items()]},
        "top10": {RISK_METHODS[k]: _clean(float(scores.loc[label, "top 10% km"]))
                  for k, label in [("model", "Gradient boosting"), ("past_breaks", "Past breaks on the pipe"),
                                   ("age", "Pipe age"), ("city_condition", "City condition score (today)")]},
        "segments": _records(segs.fillna({"street": ""})),
        "paper": [{"method": RISK_METHODS[k], "auc_pr": _clean(float(paper.loc[label, "AUC-PR"])),
                   "roc_auc": _clean(float(paper.loc[label, "ROC AUC"])), "lift": _clean(float(paper.loc[label, "× random"]))}
                  for k, label in [("model", "Gradient boosting"), ("past_breaks", "Past breaks on the pipe"),
                                   ("age", "Pipe age"), ("city_condition", "City condition score (today)")]],
    }


NETWORK_RULES = {"oldest": "Oldest first", "past breaks": "Most past breaks", "likelihood": "Break model",
                 "risk": "Risk per dollar"}


def network_data(folder: Path = TABLE_DIR) -> dict | None:
    """Valve segments and the renewal budget curve, if ``kops network`` has run."""
    if not (folder / "renewal_budget_curve.csv").exists():
        return None
    curve = load_table("renewal_budget_curve", folder)
    summary = load_table("network_summary", folder).iloc[0]
    valves = load_table("network_valves", folder)
    budgets = sorted(curve["budget_m"].unique())
    piv = curve.pivot(index="budget_m", columns="strategy", values="chance_over_target").reindex(budgets)
    brk = curve.pivot(index="budget_m", columns="strategy", values="breaks").reindex(budgets)
    ref = min(budgets, key=lambda b: abs(b - 8.3))
    return {
        "budgets": [_clean(float(b)) for b in budgets],
        "series": [{"key": k, "name": v, "values": [_clean(float(x)) for x in piv[k]],
                    "breaks": [_clean(float(x)) for x in brk[k]]} for k, v in NETWORK_RULES.items()],
        "segments": int(summary["segments"]),
        "median_customers": _clean(float(summary["median_customers"])),
        "valves_100": int((valves["extra_customers"] >= 100).sum()),
        "reference_budget": _clean(float(ref)),
        "none": _clean(float(piv.iloc[0].mean())),
        "at_ref": {k: _clean(float(piv.loc[ref, k])) for k in NETWORK_RULES},
        "breaks_at_ref": {k: _clean(float(brk.loc[ref, k])) for k in NETWORK_RULES},
    }


def energy_data(folder: Path = TABLE_DIR) -> dict:
    b = load_table("energy_benchmark", folder, index_col=0)
    ranked = b[b["ranked"] & ~b["check_data"]]
    top = ranked.sort_values("excess_gj", ascending=False).head(10)
    by_year = load_table("energy_by_year", folder)
    groups = load_table("energy_ontario_groups", folder, index_col=0)
    of = load_table("energy_ontario_facilities", folder, index_col=0)
    oclean = of[of["regional_percentile"].notna() & ~of["check_data"].astype(bool)]
    otop = oclean.sort_values("excess_gj", ascending=False).head(10)
    return {
        "top": _records(top[["facility", "group", "eui", "peer_median_eui", "ratio_to_peers", "excess_gj"]]),
        "excess_total": float(ranked["excess_gj"].sum()),
        "excess_share": float(ranked["excess_gj"].sum() / ranked["site_norm_gj"].sum()),
        "by_year": _records(by_year),
        "ontario_groups": _records(groups.reset_index(names="group")),
        "ontario_top": _records(otop[["facility", "group", "eui", "regional_median", "regional_percentile", "excess_gj"]]),
        "ontario_excess": float(oclean["excess_gj"].sum()),
        "ontario_share_above": float((oclean["regional_percentile"] > 0.5).mean()),
    }


def build(folder: Path = TABLE_DIR) -> dict:
    return {"generated": dt.date.today().isoformat(), "calls": calls_data(folder), "demand": demand_data(folder),
            "risk": risk_data(folder), "network": network_data(folder),
            "energy": energy_data(folder)}


PLAN_YEARS = 5


def map_data(folder: Path = TABLE_DIR) -> dict | None:
    """Pipe lines, renewal candidates and the first years of every rule's plan at every budget, for the planner map.

    Plans are the ones the network report simulated (``renewal_plans``), so the map and the numbers
    beside it agree; they were ranked on exact customer counts, which the public tables give only as bands.
    """
    if not (folder / "network_map_lines.csv").exists():
        return None
    u = load_table("renewal_candidates", folder)
    lines = load_table("network_map_lines", folder)
    curve = load_table("renewal_budget_curve", folder)
    idx = {seg: i for i, seg in reversed(list(enumerate(u["segment"])))}  # first row per segment
    lines = lines[lines["segment"].isin(idx)]
    budgets = sorted(curve["budget_m"].unique())
    planned = load_table("renewal_plans", folder)
    planned = planned[planned["year"] < PLAN_YEARS]
    plans = {rule: [[[int(j), int(y)] for j, y in planned.loc[(planned["strategy"] == rule)
                                                           & np.isclose(planned["budget_m"], b), ["candidate", "year"]]
                     .itertuples(index=False)] for b in budgets] for rule in NETWORK_RULES}
    piv = {k: curve.pivot(index="budget_m", columns="strategy", values=k).reindex(budgets)
           for k in ("chance_over_target", "breaks", "customer_outages", "km_renewed")}
    return {
        "budgets": [_clean(float(b)) for b in budgets], "plan_years": PLAN_YEARS,
        "rules": [{"key": k, "name": v} for k, v in NETWORK_RULES.items()],
        "segments": {"street": u["street"].fillna("").tolist(), "km": [_clean(float(v)) for v in u["km"]],
                     "rate": [_clean(float(v)) for v in u["rate"]],
                     "customers": u["customers_band"].fillna("").tolist(),
                     "installed": [None if pd.isna(v) else int(v) for v in u["installed"]],
                     "renewable": [bool(v) for v in u["renewable"]], "cost": [_clean(float(v)) for v in u["cost"]]},
        "lines": [v for row in zip(lines["segment"].map(idx), lines["x0"], lines["y0"], lines["x1"], lines["y1"])
                  for v in map(int, row)],
        "plans": plans,
        "outcomes": {k: {rule: [_clean(float(x)) for x in piv[k][rule]] for rule in NETWORK_RULES} for k in piv},
    }


def write(site_dir: Path = SITE_DIR, folder: Path = TABLE_DIR) -> Path:
    data = build(folder)
    site_dir.mkdir(parents=True, exist_ok=True)
    planner = map_data(folder)
    if planner is not None:
        (site_dir / "map-data.js").write_text("// Generated by `kops site` from reports/data. Do not edit.\n"
                                              "window.KOPS_MAP = " + json.dumps(planner, separators=(",", ":")) + ";\n",
                                              encoding="utf-8")
    path = site_dir / "data.js"
    path.write_text("// Generated by `kops site` from reports/data. Do not edit.\nwindow.KOPS_DATA = "
                    + json.dumps(data, indent=1, ensure_ascii=False) + ";\n", encoding="utf-8")
    return path
