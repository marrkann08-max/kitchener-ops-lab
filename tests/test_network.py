import json

import pandas as pd
import pytest

from kitchener_ops.risk.network import main_breaks, path_centre, pipes, street_names, to_metres


def test_path_centre_is_mean_vertex():
    g = json.dumps({"paths": [[[-80.0, 43.0], [-80.2, 43.2]]]})
    assert path_centre(g) == pytest.approx((-80.1, 43.1))
    assert all(v != v for v in path_centre(None))  # NaN


def test_to_metres_scale():
    x0, y0 = to_metres(-80.5, 43.45)
    x1, y1 = to_metres(-80.5, 43.46)
    assert y1 - y0 == pytest.approx(1111, abs=2)


def mains_frame():
    return pd.DataFrame({
        "WATMAINID": [1, 2], "MATERIAL": ["CI", "pvc "], "PIPE_SIZE_MM": [150, 200], "Shape__Length": [100.0, 50.0],
        "INSTALLATION_DATE": pd.to_datetime(["1955-01-01", "2001-06-01"], utc=True), "LINED": ["NO", "YES"],
        "PRESSURE_ZONE": ["KIT 5", None], "OWNERSHIP": ["KITCHENER", "Kitchener"], "CONDITION_SCORE": [4.5, -1],
        "geometry": [json.dumps({"paths": [[[-80.5, 43.4], [-80.5, 43.41]]]}), None],
        "ROADSEGMENTID": [1223, 0],
    })


def test_pipes_cleans_attributes():
    p = pipes(mains_frame())
    assert p["material"].tolist() == ["CI", "PVC"]
    assert p["installed"].dt.tz is None
    assert p["lined"].tolist() == [0, 1]
    assert p["condition_score"].isna().tolist() == [False, True]  # -1 is a placeholder
    assert p["ownership"].tolist() == ["KITCHENER", "KITCHENER"]
    assert p["segment"].tolist() == ["R1223", "P2"]


def test_main_breaks_links_only_current_pipes_and_skips_service_breaks():
    b = pd.DataFrame({
        "BREAK_TYPE": ["MAIN", "MAIN", "SERVICE"], "ASSETID": [1, 99, 1],
        "INCIDENT_DATE": pd.to_datetime(["2020-01-05", "2019-03-01", "2021-01-01"], utc=True),
        "geometry": [json.dumps({"x": -80.5, "y": 43.4}), None, None],
    })
    out = main_breaks(b, [1, 2])
    assert len(out) == 2
    assert out["date"].tolist() == [pd.Timestamp("2019-03-01"), pd.Timestamp("2020-01-05")]
    assert out["pipe_id"].isna().tolist() == [True, False]


def test_pipes_without_length_are_dropped():
    m = mains_frame()
    m.loc[1, "Shape__Length"] = float("nan")
    assert pipes(m)["pipe_id"].tolist() == [1]


def test_street_names_skip_placeholders():
    b = pd.DataFrame({"ROADSEGMENTID": [5, 5, 5, 0, 7], "STREET": ["KING ST W", "KING ST W", "QUEEN ST", "X", "NA"]})
    assert street_names(b).to_dict() == {"R5": "King St W"}
