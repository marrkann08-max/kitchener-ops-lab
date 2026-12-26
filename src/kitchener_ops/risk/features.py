"""Point-in-time snapshots of the network: features known at a cutoff, breaks in the window after it.

Only pipes still in service today are in the inventory, so a snapshot taken in the past
misses pipes that broke and were replaced since then. Their breaks are kept as located
events and still count towards each pipe's neighbourhood.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

NUMERIC = [
    "diameter_mm", "log_length_m", "age_years", "install_year", "lined",
    "breaks_all", "breaks_5y", "breaks_2y", "years_since_break", "breaks_per_km",
    "nearby_breaks_10y", "nearby_breaks_3y",
]
CATEGORICAL = ["material", "pressure_zone", "ownership"]
FEATURES = NUMERIC + CATEGORICAL
NEARBY_M = 300.0
NEVER = 60.0  # years_since_break for pipes with no recorded break


def _count(breaks: pd.DataFrame, since: pd.Timestamp, before: pd.Timestamp) -> pd.Series:
    b = breaks[(breaks["date"] >= since) & (breaks["date"] < before)].dropna(subset=["pipe_id"])
    return b.groupby(b["pipe_id"].astype("int64")).size()


def _nearby(pipes: pd.DataFrame, breaks: pd.DataFrame, since, before, radius=NEARBY_M) -> np.ndarray:
    b = breaks[(breaks["date"] >= since) & (breaks["date"] < before)].dropna(subset=["x", "y"])
    out = np.zeros(len(pipes))
    ok = pipes[["x", "y"]].notna().all(axis=1).to_numpy()
    if len(b) == 0 or not ok.any():
        return out
    tree = cKDTree(b[["x", "y"]].to_numpy())
    out[ok] = [len(i) for i in tree.query_ball_point(pipes.loc[ok, ["x", "y"]].to_numpy(), r=radius)]
    return out


def snapshot(pipes: pd.DataFrame, breaks: pd.DataFrame, cutoff, window_years: int = 3) -> pd.DataFrame:
    """Features for every pipe in service at ``cutoff`` and its breaks over the next ``window_years``."""
    cutoff = pd.Timestamp(cutoff)
    end = cutoff + pd.DateOffset(years=window_years)
    p = pipes[pipes["installed"].isna() | (pipes["installed"] < cutoff)].copy()
    ids = p["pipe_id"]
    years = lambda n: cutoff - pd.DateOffset(years=n)  # noqa: E731
    p["cutoff"] = cutoff
    p["log_length_m"] = np.log1p(p["length_m"])
    p["age_years"] = (cutoff - p["installed"]).dt.days / 365.25
    p["install_year"] = p["installed"].dt.year
    p["breaks_all"] = ids.map(_count(breaks, pd.Timestamp.min, cutoff)).fillna(0).to_numpy()
    p["breaks_5y"] = ids.map(_count(breaks, years(5), cutoff)).fillna(0).to_numpy()
    p["breaks_2y"] = ids.map(_count(breaks, years(2), cutoff)).fillna(0).to_numpy()
    past = breaks[breaks["date"] < cutoff].dropna(subset=["pipe_id"])
    last = past.groupby(past["pipe_id"].astype("int64"))["date"].max()
    p["years_since_break"] = ((cutoff - ids.map(last)).dt.days / 365.25).fillna(NEVER).clip(upper=NEVER).to_numpy()
    p["breaks_per_km"] = p["breaks_all"] / (p["length_m"].clip(lower=10) / 1000)
    # Breaks on other mains nearby: the pipe's own breaks are taken out of the count.
    for n in (10, 3):
        own = ids.map(_count(breaks, years(n), cutoff)).fillna(0).to_numpy()
        p[f"nearby_breaks_{n}y"] = np.maximum(_nearby(p, breaks, years(n), cutoff) - own, 0)
    p["future_breaks"] = ids.map(_count(breaks, cutoff, end)).fillna(0).astype(int).to_numpy()
    p["broke"] = (p["future_breaks"] > 0).astype(int)
    for c in CATEGORICAL:
        p[c] = p[c].astype("category")
    return p.reset_index(drop=True)
