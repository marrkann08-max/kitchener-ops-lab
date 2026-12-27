import json

import numpy as np
import pandas as pd
import pytest
from test_risk_report import raw_network

from kitchener_ops.risk import survivorship as S
from kitchener_ops.risk.network import main_breaks, pipes


def with_gone_pipe(n_breaks=6):
    """The fixture network plus a cast iron main that broke repeatedly and is not in today's inventory."""
    mains, breaks = raw_network()
    x, y = json.loads(mains["geometry"].iloc[0])["paths"][0][0]
    dates = pd.date_range("2003-03-01", periods=n_breaks, freq="400D").tz_localize("UTC")
    gone = pd.DataFrame({"BREAK_TYPE": "MAIN", "ASSETID": 999_001, "INCIDENT_DATE": dates, "ROADSEGMENTID": 7,
                         "STREET": "OLD ST", "ASSET_MATERIAL": "CI", "ASSET_SIZE": 150, "ASSET_YEAR_INSTALLED": "1950",
                         "geometry": json.dumps({"x": x, "y": y})})
    return mains, pd.concat([breaks, gone], ignore_index=True)


def test_ghost_pipes_rebuild_gone_mains_from_break_records():
    mains, breaks = with_gone_pipe()
    P = pipes(mains)
    g = S.ghost_pipes(breaks, P)
    assert list(g["pipe_id"]) == [999_001]
    row = g.iloc[0]
    assert row.material == "CI" and row.diameter_mm == 150 and row.installed == pd.Timestamp("1950-01-01")
    last = breaks.loc[breaks["ASSETID"] == 999_001, "INCIDENT_DATE"].max()
    assert row.removed == pd.Timestamp(f"{last.year + 1}-01-01")
    assert row.length_m == P.loc[P["material"] == "CI", "length_m"].median()
    assert set(g.columns) == set(P.columns) | {"removed"}


def test_capture_bounds_bracket_the_capture_on_todays_pipes():
    mains, breaks = with_gone_pipe()
    P = pipes(mains)
    B = main_breaks(breaks, P["pipe_id"])
    test = S.snapshots(P, B, ["2004-01-01"]).assign(model=lambda d: d["breaks_all"] + 1e-6 * d["length_m"])
    b = S.capture_bounds(test, B, "2004-01-01")
    assert b["breaks_on_gone_pipes"] > 0
    assert b["low"] <= b["capture"] <= b["high"] or b["capture"] == pytest.approx(b["high"])
    assert b["low"] < b["high"]


def test_with_ghosts_reports_each_window():
    mains, breaks = with_gone_pipe()
    out = S.with_ghosts(pipes(mains), breaks, (2018, 2021), max_iter=30)
    assert list(out.index) == [2018, 2021]
    assert out["trained with ghost pipes"].between(0, 1).all()
    assert (out["ghost pipe-years in training"] > 0).all()
    assert np.all(out["low"] <= out["high"])


def test_survivorship_section_says_whether_ghosts_matter():
    from kitchener_ops.risk.report import survivorship_section
    sv = pd.DataFrame({"breaks on today's pipes": [230, 215], "breaks not on today's pipes": [54, 5],
                       "capture": [.50, .52], "low": [.41, .505], "high": [.60, .527],
                       "trained with ghost pipes": [.455, .549]}, index=[2012, 2024])
    text = "\n".join(survivorship_section(sv, 230))
    assert "19 points wide for 2012 and 2 for 2024" in text
    assert "in both directions" in text and "230 mains" in text
