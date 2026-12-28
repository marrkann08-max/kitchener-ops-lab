"""A small network where the right isolation answers can be worked out by hand.

    A ---1--- B ---2--- C ---3--- D ------4------ E
                                  |
                                  5
                                  |
                                  F

Valves sit on pipe 2 at both ends and on pipe 4 at its D end. Pipe 4 is three units long, so
when the network splits, the side holding it is the longer one and keeps supply.
"""
import json

import numpy as np
import pandas as pd
import pytest

from kitchener_ops.risk import segments as G

LON, LAT, STEP = -80.5, 43.45, 0.001
NODES = {"A": (0, 0), "B": (1, 0), "C": (2, 0), "D": (3, 0), "E": (6, 0), "F": (3, -1)}
PIPES = {1: "AB", 2: "BC", 3: "CD", 4: "DE", 5: "DF"}


def ll(n):
    x, y = NODES[n]
    return [LON + x * STEP, LAT + y * STEP]


def mains(lengths=None):
    rows = []
    for pid, (a, b) in PIPES.items():
        rows.append({"WATMAINID": pid, "PRESSURE_ZONE": "Z1", "PIPE_SIZE_MM": 150, "CRITICALITY": 5,
                     "geometry": json.dumps({"paths": [[ll(a), ll(b)]]})})
    return pd.DataFrame(rows)


def valve(vid, pipe, node, status="OPEN"):
    x, y = ll(node)
    return {"WATVALVEID": vid, "REL_WATMAINID": pipe, "STATUS": status, "INTENDED_OPERATING_POSITION": status,
            "geometry": json.dumps({"x": x, "y": y})}


@pytest.fixture
def net():
    edges, nodes = G.pipe_graph(mains())
    v = G.place_valves(pd.DataFrame([valve(1, 2, "B"), valve(2, 2, "C"), valve(3, 4, "D")]), edges)
    se, sn, links = G.segments(edges, nodes, v)
    customers = {1: 10, 2: 1, 3: 20, 4: 5, 5: 7}
    services = pd.DataFrame({"REL_WATERMAINID": [p for p, n in customers.items() for _ in range(n)]})
    services = services.assign(STATUS="ACTIVE", CATEGORY="ADDRESS")
    hydrants = pd.DataFrame({"REL_WATMAINID": [3, 4], "STATUS": "IN SERVICE"})
    w = G.edge_weights(edges, services, hydrants)
    return edges, se, links, w


def seg_of(edges, se, pipe):
    return int(se[edges.index[edges["pipe_id"] == pipe][0]])


def test_valves_split_the_network_into_segments(net):
    edges, se, links, _ = net
    assert se.nunique() == 4  # {1}, {2}, {3, 5}, {4}
    assert seg_of(edges, se, 3) == seg_of(edges, se, 5)
    assert len({seg_of(edges, se, p) for p in (1, 2, 3, 4)}) == 4


def test_closing_a_segment_cuts_off_the_shorter_side(net):
    edges, se, links, w = net
    cons = G.consequences(se, links, w)
    # Closing pipe 2 leaves {1} (1 unit) and {3, 4, 5} (5 units): {1} loses supply.
    two = cons.loc[seg_of(edges, se, 2)]
    assert two["customers_out"] == pytest.approx(1 + 10)
    assert two["segments_cut_off"] == 1
    # Closing {3, 5} leaves {1, 2} (2 units) and {4} (3 units): {1, 2} loses supply.
    mid = cons.loc[seg_of(edges, se, 3)]
    assert mid["customers_out"] == pytest.approx(20 + 7 + 1 + 10)
    assert mid["hydrants_out"] == pytest.approx(1)  # pipe 4's hydrant stays in service


def test_stuck_valve_never_reduces_the_shutdown(net):
    edges, se, links, w = net
    cons = G.consequences(se, links, w)
    vf = G.valve_failure(se, links, cons, w)
    assert (vf["extra_customers"] >= 0).all()


def square_loop():
    """A ---1--- B, B ---2--- C, C ---3--- D, D ---4--- A, with a valve at the start of every pipe."""
    corners = {"A": (0, 0), "B": (1, 0), "C": (1, 1), "D": (0, 1)}
    pts = {k: [LON + x * STEP, LAT + y * STEP] for k, (x, y) in corners.items()}
    order = [(1, "A", "B"), (2, "B", "C"), (3, "C", "D"), (4, "D", "A")]
    m = pd.DataFrame([{"WATMAINID": pid, "PRESSURE_ZONE": "Z1", "PIPE_SIZE_MM": 150, "CRITICALITY": 5,
                       "geometry": json.dumps({"paths": [[pts[a], pts[b]]]})} for pid, a, b in order])
    v = pd.DataFrame([{"WATVALVEID": 10 + pid, "REL_WATMAINID": pid, "STATUS": "OPEN", "INTENDED_OPERATING_POSITION": "OPEN",
                       "geometry": json.dumps({"x": pts[a][0], "y": pts[a][1]})} for pid, a, _ in order])
    return m, v


def test_stuck_valve_on_a_loop_widens_the_shutdown():
    m, v = square_loop()
    edges, nodes = G.pipe_graph(m)
    se, sn, links = G.segments(edges, nodes, G.place_valves(v, edges))
    customers = {1: 4, 2: 6, 3: 8, 4: 2}
    services = pd.DataFrame({"REL_WATERMAINID": [p for p, n in customers.items() for _ in range(n)],
                             "STATUS": "ACTIVE", "CATEGORY": "ADDRESS"})
    w = G.edge_weights(edges, services, pd.DataFrame({"REL_WATMAINID": [], "STATUS": []}))
    cons = G.consequences(se, links, w)
    # On a loop, closing one pipe cuts off nothing else.
    for pid, n in customers.items():
        assert cons.loc[seg_of(edges, se, pid), "customers_out"] == pytest.approx(n)
    vf = G.valve_failure(se, links, cons, w).set_index("valve_id")
    # Valve 12 sits between pipe 1 (at B) and pipe 2: if it sticks, both close together.
    assert vf.loc[12, "customers_if_stuck"] == pytest.approx(4 + 6)
    assert vf.loc[12, "extra_customers"] == pytest.approx(4)


def test_closed_valves_are_permanent_boundaries():
    edges, nodes = G.pipe_graph(mains())
    v = G.place_valves(pd.DataFrame([valve(1, 2, "B", status="CLOSED")]), edges)
    se, sn, links = G.segments(edges, nodes, v)
    services = pd.DataFrame({"REL_WATERMAINID": [1, 3], "STATUS": "ACTIVE", "CATEGORY": "ADDRESS"})
    w = G.edge_weights(edges, services, pd.DataFrame({"REL_WATMAINID": [], "STATUS": []}))
    iso = G.Isolation(se, links, w)
    # Two zones: {1} and everything else. Neither can lose supply through the closed valve.
    assert len(np.unique(iso.zone[iso.zone >= 0])) == 2


def test_tee_on_a_pipe_middle_is_joined():
    m = mains()
    # Pipe 6 ends at the midpoint of pipe 1, where pipe 1 has a vertex but no break.
    mid = [LON + 0.5 * STEP, LAT]
    m.loc[0, "geometry"] = json.dumps({"paths": [[ll("A"), mid, ll("B")]]})
    m = pd.concat([m, pd.DataFrame([{"WATMAINID": 6, "PRESSURE_ZONE": "Z1", "PIPE_SIZE_MM": 150, "CRITICALITY": 5,
                                      "geometry": json.dumps({"paths": [[mid, [mid[0], LAT + STEP]]]})}])])
    edges, nodes = G.pipe_graph(m)
    assert (edges["pipe_id"] == 1).sum() == 2  # split at the tee
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    g = coo_matrix((np.ones(len(edges)), (edges["u"], edges["v"])), shape=(len(nodes), len(nodes)))
    assert connected_components(g, directed=False)[0] == 1


def test_a_pressure_zone_keeps_its_own_supply(net):
    edges, se, links, w = net
    # Put pipes 3, 4 and 5 in their own zone: closing pipe 2 no longer cuts them off from pipe 1's side,
    # and closing {3, 5} leaves pipe 4 as the longest part of zone Z2.
    zone = edges["pipe_id"].map({1: "Z1", 2: "Z1", 3: "Z2", 4: "Z2", 5: "Z2"})
    cons = G.consequences(se, links, w, zone)
    assert cons.loc[seg_of(edges, se, 2), "customers_out"] == pytest.approx(1)
    assert cons.loc[seg_of(edges, se, 3), "customers_out"] == pytest.approx(20 + 7)


def test_road_names_prefer_the_roads_layer():
    from kitchener_ops.risk.network_report import road_names
    roads = pd.DataFrame({"ROADSEGMENTID": [11, 12], "STREET": ["KING ST W", None]})
    breaks = pd.DataFrame({"ROADSEGMENTID": [12, 12, 13], "STREET": ["Queen St", "Queen St", "Weber St"],
                           "BREAK_TYPE": "MAIN"})
    names = road_names(roads, breaks)
    assert names["R11"] == "King St W"


def test_ranked_settles_near_ties_by_the_last_key_whatever_the_input_order():
    df = pd.DataFrame({"extra": [30.0, 30.0 + 1e-10, 30.0 - 1e-10, 31.0], "valve_id": [7, 3, 5, 1]},
                      index=[10, 10, 11, 12])  # repeated labels must not matter either
    want = [1, 3, 5, 7]
    for perm in ([0, 1, 2, 3], [3, 2, 1, 0], [2, 0, 3, 1]):
        got = G.ranked(df.iloc[perm], ["extra", "valve_id"], ascending=[False, True])
        assert got["valve_id"].tolist() == want
    assert G.ranked(df, ["extra", "valve_id"], ascending=[False, True], decimals=12)["valve_id"].tolist() == [1, 3, 7, 5]
