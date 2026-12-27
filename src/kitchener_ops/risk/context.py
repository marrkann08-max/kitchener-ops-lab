"""Surroundings of each main from other City layers, and a test of whether they help.

The break literature points at operating pressure, traffic loading and service connections
(each tap is a weak point). Kitchener publishes all three: static pressure at every
hydrant, traffic counts and truck and bus routes per road segment, and every service pipe
with the main it connects to and its install date. ``ablation`` adds them to the model one
at a time and together, on the same backtest windows as the main results.

What each feature knows at a snapshot date:
- services per km: only services installed before it;
- pressure: only hydrants installed before it, but every reading is dated 2025-2026, so the
  value is today's (static pressure is set by ground elevation and the pressure zone, which
  rarely change);
- traffic: only counts made in an earlier year;
- truck routes, bus routes and road class: today's values, with no history. These are also
  scored on the latest window alone, where today's values are close to the truth.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .features import FEATURES
from .model import FIRST_CUTOFF, BreakRateModel, capture, snapshots
from .network import to_metres

STATIC = ["truck_route", "bus_route", "road_class"]  # today's values only
CONTEXT = ["pressure_psi", "log_aadt"] + STATIC + ["services_per_km"]
NEAREST_HYDRANT_M = 300.0


def pressure(pipes: pd.DataFrame, hydrants: pd.DataFrame, before=None) -> pd.Series:
    """Median static pressure of the hydrants on each main, else the nearest within 300 m.

    With ``before``, only hydrants installed earlier count.
    """
    h = hydrants[pd.to_numeric(hydrants["STATIC_PRESSURE_PSI"], errors="coerce") > 0]
    if before is not None and "INSTALLATION_DATE" in h:
        installed = pd.to_datetime(h["INSTALLATION_DATE"]).dt.tz_localize(None)
        h = h[installed.isna() | (installed < pd.Timestamp(before))]
    psi = pd.to_numeric(h["STATIC_PRESSURE_PSI"])
    on_main = psi.groupby(pd.to_numeric(h["REL_WATMAINID"], errors="coerce")).median()
    pressure = pipes["pipe_id"].map(on_main)
    xy = np.array([[json.loads(g).get("x", np.nan), json.loads(g).get("y", np.nan)] if isinstance(g, str) else [np.nan] * 2
                   for g in h.get("geometry", pd.Series(index=h.index, dtype=object))]).reshape(-1, 2)
    ok = ~np.isnan(xy).any(axis=1)
    if ok.any() and pipes[["x", "y"]].notna().all(axis=None):
        hx, hy = to_metres(xy[ok, 0], xy[ok, 1])
        d, i = cKDTree(np.c_[hx, hy]).query(pipes[["x", "y"]].to_numpy())
        nearest = pd.Series(np.where(d <= NEAREST_HYDRANT_M, psi.to_numpy()[ok][i], np.nan), index=pipes.index)
        pressure = pressure.fillna(nearest)
    return pressure


def pipe_context(pipes: pd.DataFrame, hydrants: pd.DataFrame, roads: pd.DataFrame) -> pd.DataFrame:
    """Today's context per pipe, indexed like ``pipes``, plus the year each traffic count was made."""
    out = pd.DataFrame(index=pipes.index)
    out["pressure_psi"] = pressure(pipes, hydrants)
    r = roads.drop_duplicates("ROADSEGMENTID").set_index("ROADSEGMENTID")
    seg = pd.to_numeric(pipes["segment"].str[1:], errors="coerce").where(pipes["segment"].str[0] == "R")
    on_road = seg.isin(r.index)
    out["log_aadt"] = np.log1p(pd.to_numeric(seg.map(r["AADT"]), errors="coerce").clip(lower=0))
    out["aadt_year"] = pd.to_numeric(seg.map(r["AADT_YEAR"]), errors="coerce") if "AADT_YEAR" in r else np.nan
    out["truck_route"] = (seg.map(r["TRUCK_ACCESS"]).fillna("NO ACCESS") != "NO ACCESS").astype(float).where(on_road)
    out["bus_route"] = (seg.map(r["BUS_ROUTE"]) == "Y").astype(float).where(on_road)
    out["road_class"] = seg.map(r["CARTO_CLASS"]).fillna("none").astype(str)
    return out


def add_context(snaps: pd.DataFrame, context: pd.DataFrame, pipes: pd.DataFrame, services: pd.DataFrame,
                hydrants: pd.DataFrame | None = None) -> pd.DataFrame:
    """Join context as known at each snapshot's cutoff (see the module notes)."""
    s = snaps.copy()
    by_pipe = context.set_index(pipes["pipe_id"].to_numpy())
    for c in STATIC + ["pressure_psi", "log_aadt"]:
        s[c] = s["pipe_id"].map(by_pipe[c]).to_numpy()
    counted = s["pipe_id"].map(by_pipe["aadt_year"]).to_numpy()
    s["log_aadt"] = s["log_aadt"].where(~(counted >= s["cutoff"].dt.year.to_numpy()))
    s["road_class"] = s["road_class"].astype(str).astype("category")
    svc = services.dropna(subset=["REL_WATERMAINID"])
    main = pd.to_numeric(svc["REL_WATERMAINID"], errors="coerce")
    installed = pd.to_datetime(svc["INSTALLATION_DATE"]).dt.tz_localize(None)
    count = np.zeros(len(s))
    for cutoff, rows in s.groupby("cutoff").indices.items():
        in_place = main[installed < cutoff].value_counts()
        count[rows] = s["pipe_id"].iloc[rows].map(in_place).fillna(0).to_numpy()
        if hydrants is not None:
            psi = pressure(pipes, hydrants, before=cutoff).set_axis(pipes["pipe_id"].to_numpy())
            s.loc[s.index[rows], "pressure_psi"] = s["pipe_id"].iloc[rows].map(psi).to_numpy()
    s["services_per_km"] = count / (s["length_m"].clip(lower=10).to_numpy() / 1000)
    return s


def ablation(pipes: pd.DataFrame, breaks: pd.DataFrame, services: pd.DataFrame, hydrants: pd.DataFrame,
             roads: pd.DataFrame, test_cutoffs, window_years: int = 3, **model_kw) -> pd.DataFrame:
    """Top-10%-km capture per test window for the current features, each addition, and all of them."""
    last = max(test_cutoffs)
    allp = snapshots(pipes, breaks, [f"{y}-01-01" for y in range(FIRST_CUTOFF, last + 1)], window_years)
    allp = add_context(allp, pipe_context(pipes, hydrants, roads), pipes, services, hydrants)
    years = allp["cutoff"].dt.year
    sets = {"current features": FEATURES, **{f"+ {c}": FEATURES + [c] for c in CONTEXT}, "+ all six": FEATURES + CONTEXT}
    rows = {}
    for label, feats in sets.items():
        caps = {}
        for t in test_cutoffs:
            train, test = allp[years <= t - window_years], allp[years == t]
            score = BreakRateModel(features=tuple(feats), **model_kw).fit(train).expected_breaks(test)
            caps[t] = capture(test.assign(score=score), "score", (0.10,))[0.10]
        rows[label] = caps
    out = pd.DataFrame(rows).T
    out["mean"] = out.mean(axis=1)
    return out
