"""Build the data file behind the results site (``docs/``) from the saved report tables."""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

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
    weekly = bt[["actual", "mean"]].resample("W-MON", label="left", closed="left").sum()
    days = bt.resample("W-MON", label="left", closed="left").size()
    weekly = weekly[days == 7]  # whole weeks only
    methods = []
    for col, label in DEMAND_METHODS.items():
        s = point_scores(bt["actual"], bt[col])
        methods.append({"method": label, "wape": s["wape"], "mae": s["mae"], "bias": s["bias"]})
    iv = interval_scores(bt["actual"], bt["lo"], bt["hi"])
    # Same definition as the report's weekly WAPE: calendar weeks ending Sunday, partial weeks included.
    report_weeks = bt[["actual", "mean"]].resample("W-SUN").sum()
    wk = point_scores(report_weeks["actual"], report_weeks["mean"])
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
    out["yearly"] = _records(yearly.merge(staffing[["year", "implied agents", "needed for 80/30", "gap"]], on="year", how="left")
                             .rename(columns={"implied agents": "implied", "needed for 80/30": "needed"}))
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
            "risk": risk_data(folder),
            "energy": energy_data(folder)}


def write(site_dir: Path = SITE_DIR, folder: Path = TABLE_DIR) -> Path:
    data = build(folder)
    site_dir.mkdir(parents=True, exist_ok=True)
    path = site_dir / "data.js"
    path.write_text("// Generated by `kops site` from reports/data. Do not edit.\nwindow.KOPS_DATA = "
                    + json.dumps(data, indent=1, ensure_ascii=False) + ";\n", encoding="utf-8")
    return path
