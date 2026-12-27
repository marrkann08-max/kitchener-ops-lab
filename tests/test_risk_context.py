import json

import numpy as np
import pandas as pd
from test_risk_report import raw_network

from kitchener_ops.risk import context
from kitchener_ops.risk.network import main_breaks, pipes


def layers(mains, seed=0):
    rng = np.random.default_rng(seed)
    ids = mains["WATMAINID"].to_numpy()
    services = pd.DataFrame({
        "REL_WATERMAINID": rng.choice(ids, 3000),
        "INSTALLATION_DATE": pd.to_datetime(rng.choice(["1960-01-01", "2015-06-01", "2022-06-01"], 3000)).tz_localize("UTC"),
    })
    first = json.loads(mains["geometry"].iloc[0])["paths"][0][0]
    hydrants = pd.DataFrame({"REL_WATMAINID": [ids[0], ids[0], 999999], "STATIC_PRESSURE_PSI": [70.0, 80.0, 60.0],
                             "geometry": [json.dumps({"x": first[0], "y": first[1]})] * 3})
    segs = np.unique(mains["ROADSEGMENTID"])
    roads = pd.DataFrame({"ROADSEGMENTID": segs, "AADT": 1000, "TRUCK_ACCESS": "NO ACCESS", "BUS_ROUTE": "N",
                          "CARTO_CLASS": "Local Street"})
    roads.loc[0, ["AADT", "TRUCK_ACCESS", "BUS_ROUTE", "CARTO_CLASS"]] = [20000, "24HR", "Y", "Arterial"]
    return services, hydrants, roads


def test_pipe_context_uses_the_main_hydrants_then_the_nearest():
    mains, _ = raw_network()
    P = pipes(mains)
    _, hydrants, roads = layers(mains)
    c = context.pipe_context(P, hydrants, roads)
    assert c.loc[P["pipe_id"] == mains["WATMAINID"].iloc[0], "pressure_psi"].item() == 75.0  # median on its own main
    assert c["pressure_psi"].notna().mean() > 0.01  # neighbours within 300 m take the nearest hydrant's value
    arterial = P["segment"] == f"R{roads['ROADSEGMENTID'].iloc[0]}"
    assert (c.loc[arterial, "truck_route"] == 1).all() and (c.loc[~arterial, "truck_route"] == 0).all()


def test_services_count_only_those_in_place_at_the_cutoff():
    mains, breaks = raw_network()
    P = pipes(mains)
    services, hydrants, roads = layers(mains)
    snaps = context.snapshots(P, main_breaks(breaks, P["pipe_id"]), ["2010-01-01", "2020-01-01", "2024-01-01"])
    s = context.add_context(snaps, context.pipe_context(P, hydrants, roads), P, services)
    total = s.groupby("cutoff").apply(lambda g: (g["services_per_km"] * g["length_m"].clip(lower=10) / 1000).sum())
    assert total.is_monotonic_increasing and total.iloc[0] < total.iloc[-1]


def test_ablation_scores_every_feature_set():
    mains, breaks = raw_network()
    P = pipes(mains)
    out = context.ablation(P, main_breaks(breaks, P["pipe_id"]), *layers(mains), test_cutoffs=(2018, 2021), max_iter=30)
    assert list(out.index) == ["current features", *[f"+ {c}" for c in context.CONTEXT], "+ all six"]
    assert out[[2018, 2021]].stack().between(0, 1).all()


def test_context_section_calls_small_differences_noise():
    from kitchener_ops.risk.report import context_section

    abl = pd.DataFrame({2021: [0.50, 0.49, 0.48], 2024: [0.52, 0.51, 0.50]},
                       index=["current features", "+ pressure_psi", "+ all six"])
    abl["mean"] = abl.mean(axis=1)
    text = "\n".join(context_section(abl))
    assert "None of them raises mean capture" in text and "noise" in text


def test_traffic_counts_and_hydrants_are_only_used_once_they_exist():
    mains, breaks = raw_network()
    P = pipes(mains)
    services, hydrants, roads = layers(mains)
    roads["AADT_YEAR"] = 2019
    hydrants["INSTALLATION_DATE"] = pd.to_datetime(["1990-01-01", "2022-01-01", "1990-01-01"]).tz_localize("UTC")
    snaps = context.snapshots(P, main_breaks(breaks, P["pipe_id"]), ["2015-01-01", "2024-01-01"])
    s = context.add_context(snaps, context.pipe_context(P, hydrants, roads), P, services, hydrants)
    early, late = s[s["cutoff"].dt.year == 2015], s[s["cutoff"].dt.year == 2024]
    assert early["log_aadt"].isna().all() and late["log_aadt"].notna().any()
    first = mains["WATMAINID"].iloc[0]
    assert early.loc[early["pipe_id"] == first, "pressure_psi"].item() == 70.0  # only the 1990 hydrant
    assert late.loc[late["pipe_id"] == first, "pressure_psi"].item() == 75.0  # both hydrants
