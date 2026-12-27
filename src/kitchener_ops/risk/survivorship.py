"""How much does a survivors-only pipe inventory distort the break model?

The published inventory holds only active mains (its schema has an ABANDONED status, but no
abandoned mains are published). A pipe that broke often and was replaced is missing from
every past snapshot, so training sees a safer network than existed, and test windows leave
out breaks on pipes that are gone now.

Two checks with open data:

- ``capture_bounds``: in each test window, breaks on pipes that are gone now could not be
  scored. Counting every one as missed gives a lower bound on capture; counting every one as
  caught gives an upper bound.
- ``ghost_pipes``: break records keep the asset ID, and often the material, size and install
  year, of pipes that no longer exist. These are rebuilt as "ghost" pipes, assumed in service
  until the end of the year of their last recorded break (the true removal date is unknown,
  and is later), and added to training only. If capture on today's pipes barely changes, the
  survivors-only training set is not what limits the model.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import FIRST_CUTOFF, WINDOW_YEARS, BreakRateModel, capture, snapshots
from .network import main_breaks, naive, point, to_metres


def ghost_pipes(raw_breaks: pd.DataFrame, pipes: pd.DataFrame) -> pd.DataFrame:
    """One row per asset that has main breaks but is not in today's inventory, shaped like ``pipes``."""
    b = raw_breaks[raw_breaks["BREAK_TYPE"] == "MAIN"].copy()
    b["asset"] = pd.to_numeric(b["ASSETID"], errors="coerce")
    b = b[b["asset"].notna() & ~b["asset"].isin(set(pipes["pipe_id"]))]
    if b.empty:
        return pipes.iloc[0:0].assign(removed=pd.Series(dtype="datetime64[ns]"))
    xy = np.array([point(g) for g in b["geometry"]]) if "geometry" in b else np.full((len(b), 2), np.nan)
    b["x"], b["y"] = to_metres(xy[:, 0], xy[:, 1])
    b["date"] = naive(b["INCIDENT_DATE"])
    for c in ("ASSET_YEAR_INSTALLED", "ASSET_MATERIAL", "ASSET_SIZE", "ROADSEGMENTID"):
        if c not in b:
            b[c] = np.nan
    year = pd.to_numeric(b["ASSET_YEAR_INSTALLED"], errors="coerce")
    b["installed"] = pd.to_datetime(year.where(year.between(1850, 2030)).astype("Int64").astype(str) + "-01-01",
                                    errors="coerce")
    first = lambda s: s.dropna().iloc[0] if s.notna().any() else np.nan  # noqa: E731
    g = b.groupby("asset")
    out = pd.DataFrame({
        "pipe_id": g.size().index.astype("int64"),
        "material": g["ASSET_MATERIAL"].agg(first).astype("string").str.upper().str.strip().fillna("UNKNOWN").to_numpy(),
        "diameter_mm": pd.to_numeric(g["ASSET_SIZE"].agg(first), errors="coerce").to_numpy(),
        "installed": g["installed"].min().to_numpy(),
        "x": g["x"].mean().to_numpy(), "y": g["y"].mean().to_numpy(),
        "removed": pd.to_datetime((g["date"].max().dt.year + 1).astype(str) + "-01-01").to_numpy(),
    })
    road = pd.to_numeric(g["ROADSEGMENTID"].agg(first), errors="coerce").to_numpy()
    out["segment"] = np.where(pd.notna(road) & (np.nan_to_num(road) > 0),
                              "R" + pd.Series(road).fillna(0).astype("int64").astype(str), "G" + out["pipe_id"].astype(str))
    # Length is unknown: use the median length of today's pipes of the same material.
    med = pipes.groupby("material")["length_m"].median()
    out["length_m"] = out["material"].map(med).fillna(pipes["length_m"].median()).astype(float)
    out["lined"] = 0
    out["pressure_zone"] = "UNKNOWN"
    out["ownership"] = "UNKNOWN"
    out["condition_score"] = np.nan
    return out[list(pipes.columns) + ["removed"]]


def capture_bounds(test: pd.DataFrame, breaks: pd.DataFrame, cutoff, score: str = "model",
                   fraction: float = 0.10, window_years: int = WINDOW_YEARS) -> dict[str, float]:
    """Capture on today's pipes, and its bounds once breaks on pipes that are gone now are counted."""
    cutoff = pd.Timestamp(cutoff)
    end = cutoff + pd.DateOffset(years=window_years)
    gone = int((breaks["pipe_id"].isna() & (breaks["date"] >= cutoff) & (breaks["date"] < end)).sum())
    on_today = float(test["future_breaks"].sum())
    caught = capture(test, score, (fraction,))[fraction] * on_today
    total = on_today + gone
    return {"capture": caught / on_today if on_today else np.nan, "low": caught / total if total else np.nan,
            "high": (caught + gone) / total if total else np.nan, "breaks_on_gone_pipes": gone,
            "share_gone": gone / total if total else np.nan}


def with_ghosts(pipes: pd.DataFrame, raw_breaks: pd.DataFrame, test_cutoffs, window_years: int = WINDOW_YEARS,
                **model_kw) -> pd.DataFrame:
    """Capture on today's pipes per test window, trained without and with ghost pipes, plus bounds."""
    ghosts = ghost_pipes(raw_breaks, pipes)
    breaks_now = main_breaks(raw_breaks, pipes["pipe_id"])
    everything = pd.concat([pipes, ghosts.drop(columns="removed")], ignore_index=True)
    breaks_all = main_breaks(raw_breaks, everything["pipe_id"])
    cutoffs = [f"{y}-01-01" for y in range(FIRST_CUTOFF, max(test_cutoffs) + 1)]
    plain = snapshots(pipes, breaks_now, cutoffs, window_years)
    full = snapshots(everything, breaks_all, cutoffs, window_years)
    removed = pd.to_datetime(full["pipe_id"].map(ghosts.set_index("pipe_id")["removed"]))
    full = full[removed.isna() | (full["cutoff"] < removed)]
    today = set(pipes["pipe_id"])
    rows = {}
    for t in test_cutoffs:
        test = plain[plain["cutoff"].dt.year == t].copy()
        train_plain = plain[plain["cutoff"].dt.year <= t - window_years]
        train_full = full[full["cutoff"].dt.year <= t - window_years]
        for c in ("material", "pressure_zone", "ownership"):
            cats = full[c].cat.categories
            test[c] = pd.Categorical(test[c].astype(str), categories=cats)
            train_plain = train_plain.assign(**{c: pd.Categorical(train_plain[c].astype(str), categories=cats)})
        test["model"] = BreakRateModel(**model_kw).fit(train_plain).expected_breaks(test)
        test["ghost_model"] = BreakRateModel(**model_kw).fit(train_full).expected_breaks(test)
        bounds = capture_bounds(test, breaks_now, f"{t}-01-01", window_years=window_years)
        rows[t] = {
            "breaks on today's pipes": int(test["future_breaks"].sum()),
            "breaks not on today's pipes": bounds["breaks_on_gone_pipes"],
            "capture": bounds["capture"], "low": bounds["low"], "high": bounds["high"],
            "trained with ghost pipes": capture(test, "ghost_model", (0.10,))[0.10],
            "ghost pipe-years in training": int((~train_full["pipe_id"].isin(today)).sum()),
        }
    return pd.DataFrame(rows).T
