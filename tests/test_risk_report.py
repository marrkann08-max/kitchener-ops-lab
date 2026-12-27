import json

import numpy as np
import pandas as pd

from kitchener_ops.risk import report


def raw_network(n=500, seed=0):
    rng = np.random.default_rng(seed)
    material = rng.choice(["CI", "PVC", "DI"], n, p=[0.3, 0.5, 0.2])
    year = np.where(material == "CI", 1955, np.where(material == "DI", 1975, 1995))
    lon, lat = -80.5 + rng.uniform(0, 0.05, n), 43.4 + rng.uniform(0, 0.05, n)
    mains = pd.DataFrame({
        "WATMAINID": np.arange(1, n + 1), "MATERIAL": material, "PIPE_SIZE_MM": 150,
        "Shape__Length": rng.uniform(60, 400, n),
        "INSTALLATION_DATE": pd.to_datetime([f"{y}-01-01" for y in year], utc=True),
        "LINED": "NO", "PRESSURE_ZONE": "KIT 5", "OWNERSHIP": "KITCHENER",
        "CONDITION_SCORE": np.where(material == "CI", 4.0, 8.5), "ROADSEGMENTID": rng.integers(1, 150, n),
        "geometry": [json.dumps({"paths": [[[x, y], [x + 0.001, y]]]}) for x, y in zip(lon, lat)],
    })
    rows = []
    for i, m in mains.iterrows():
        rate = {"CI": 0.08, "DI": 0.03, "PVC": 0.005}[m.MATERIAL]
        for d in pd.Timestamp("2000-01-01") + pd.to_timedelta(rng.uniform(0, 26 * 365, rng.poisson(rate * 26)), unit="D"):
            rows.append({"BREAK_TYPE": "MAIN", "ASSETID": m.WATMAINID, "INCIDENT_DATE": d, "ROADSEGMENTID": m.ROADSEGMENTID,
                         "STREET": f"STREET {m.ROADSEGMENTID}", "geometry": json.dumps({"x": lon[i], "y": lat[i]})})
    breaks = pd.DataFrame(rows)
    breaks["INCIDENT_DATE"] = pd.to_datetime(breaks["INCIDENT_DATE"]).dt.tz_localize("UTC")
    return mains, breaks


def test_build_report_has_every_section():
    mains, breaks = raw_network()
    text, tables = report.build_report(mains, breaks, log=lambda _: None)
    curve = tables["risk_capture_curve"]
    assert curve.iloc[0].eq(0).all() and curve.iloc[-1].eq(1).all()
    for heading in ("## Data", "## Backtest", "### Pipes in service on 2021-01-01", "### Pipes in service on 2024-01-01",
                    "### Predicted against actual", "### What drives the ranking", "## Current ranking", "## Limitations",
                    "### Against published work"):
        assert heading in text
    assert "Street " in text  # segment names come from break records
    assert "nan" not in text.lower()


def test_paper_comparison_scores_every_ranking():
    mains, breaks = raw_network()
    P = report.pipes(mains)
    pc = report.paper_comparison(P, report.main_breaks(breaks, P["pipe_id"]))
    assert list(pc.index) == list(report.SCORES.values())
    assert pc["AUC-PR"].between(0, 1).all() and pc["ROC AUC"].between(0, 1).all()
    assert 0 < pc.attrs["prevalence"] < 1
