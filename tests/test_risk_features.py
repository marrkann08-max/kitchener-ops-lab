import numpy as np
import pandas as pd

from kitchener_ops.risk.features import NEVER, snapshot


def network():
    pipes = pd.DataFrame({
        "pipe_id": [1, 2, 3], "material": ["CI", "PVC", "DI"], "diameter_mm": [150, 200, 300],
        "length_m": [100.0, 1000.0, 50.0], "installed": pd.to_datetime(["1950-01-01", "1990-01-01", "2019-06-01"]),
        "lined": 0, "pressure_zone": "KIT 5", "ownership": "KITCHENER", "condition_score": 5.0,
        "x": [0.0, 200.0, 5000.0], "y": 0.0,
    })
    breaks = pd.DataFrame({
        "date": pd.to_datetime(["2010-03-01", "2016-05-01", "2017-02-01", "2018-01-01", "2019-01-01", "2021-07-01"]),
        "pipe_id": pd.array([1, 1, 2, None, 1, 1], dtype="Int64"),
        "x": [0.0, 0.0, 200.0, 100.0, 0.0, 0.0], "y": 0.0,
    })
    return pipes, breaks


def test_snapshot_uses_only_the_past_for_features_and_the_window_for_the_target():
    p, b = network()
    s = snapshot(p, b, "2019-01-01", window_years=3).set_index("pipe_id")
    assert 3 not in s.index  # installed after the cutoff
    assert s.loc[1, "breaks_all"] == 2  # the 2019-01-01 break is on the cutoff day, so in the future window
    assert s.loc[1, "breaks_2y"] == 0 and s.loc[1, "breaks_5y"] == 1
    assert s.loc[1, "future_breaks"] == 2 and s.loc[1, "broke"] == 1
    assert s.loc[2, "future_breaks"] == 0
    assert np.isclose(s.loc[1, "years_since_break"], (pd.Timestamp("2019-01-01") - pd.Timestamp("2016-05-01")).days / 365.25)


def test_nearby_breaks_include_replaced_pipes_but_not_own_breaks():
    p, b = network()
    s = snapshot(p, b, "2019-01-01").set_index("pipe_id")
    # pipe 1 (x=0): own breaks removed; pipe 2's break at 200 m and the unlinked break at 100 m count
    assert s.loc[1, "nearby_breaks_10y"] == 2
    assert s.loc[2, "nearby_breaks_10y"] == 3  # pipe 1's breaks in 2010 and 2016 at 200 m, plus the unlinked one
    assert s.loc[2, "years_since_break"] < NEVER


def test_never_broken_pipe_gets_the_cap():
    p, b = network()
    s = snapshot(p, b, "2012-01-01").set_index("pipe_id")
    assert s.loc[2, "years_since_break"] == NEVER
    assert s["material"].dtype == "category"
