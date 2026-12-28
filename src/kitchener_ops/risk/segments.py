"""Valve isolation segments and the consequence of a main break.

To repair a break, crews close the valves around it. Everything between those valves is a
segment, and every customer on it loses water. If closing them also cuts other pipes off from
the rest of their pressure zone, those customers lose water too ("unintended isolation").
This is the segment criticality used by EPA's WNTR and by asset management plans: risk is the
chance of a break times what the break shuts off.

The network is built from open data only:

- Pipes are edges between their end points, snapped to ``SNAP_M``. Tees mapped mid-pipe (an end
  point that touches another pipe's middle) are joined when they lie within ``TEE_M``.
- A valve sits on its main (``REL_WATMAINID``) and separates the main from its nearer end.
  Normally closed valves (zone boundaries) separate too and never open.
- The City's supply points are not published, so within each pressure zone the part of the
  network holding the most pipe length after an isolation is taken to keep its supply.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .network import to_metres

SNAP_M = 0.1
TEE_M = 0.5


def ranked(df: pd.DataFrame, keys: list[str], ascending: list[bool] | bool = False, decimals: int = 6) -> pd.DataFrame:
    """``df`` sorted on ``keys`` rounded to ``decimals``, stable, so the order is the same on every platform.

    Customer counts are shares of a pipe's services, so two segments that serve the same customers
    can differ in the last bits depending on the order numpy summed them in; unrounded, those
    near-ties flip between library versions. Put an identifier last in ``keys`` to settle exact ties.
    """
    rounded = df[keys].reset_index(drop=True).apply(lambda c: c.round(decimals) if pd.api.types.is_float_dtype(c) else c)
    return df.iloc[rounded.sort_values(keys, ascending=ascending, kind="stable").index]


def _paths(geometry: str) -> np.ndarray:
    pts = [p for part in json.loads(geometry)["paths"] for p in part]
    x, y = to_metres(np.array([p[0] for p in pts]), np.array([p[1] for p in pts]))
    return np.column_stack([x, y])


def pipe_graph(mains: pd.DataFrame, snap_m: float = SNAP_M, tee_m: float = TEE_M) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pipes with end node ids ``u`` and ``v``, and nodes with metre coordinates.

    A pipe whose end touches the middle of another pipe is split there, so tees mapped without
    a vertex break still connect; the split halves keep the original ``pipe_id``.
    """
    m = mains[mains["geometry"].notna()].copy()
    m["pipe_id"] = pd.to_numeric(m["WATMAINID"], errors="coerce").astype("int64")
    geoms = [_paths(g) for g in m["geometry"]]
    ends = np.vstack([np.vstack([g[0], g[-1]]) for g in geoms])
    key = np.round(ends / snap_m).astype("int64")
    _, node_of_end = np.unique(key, axis=0, return_inverse=True)
    node_of_end = node_of_end.ravel()
    n_nodes = node_of_end.max() + 1
    xy = np.zeros((n_nodes, 2))
    xy[node_of_end] = ends

    # Tees: an end node of degree 1 lying on another pipe's interior vertex.
    degree = np.bincount(node_of_end, minlength=n_nodes)
    loose = np.flatnonzero(degree == 1)
    verts, owner, pos = [], [], []
    for i, g in enumerate(geoms):
        if len(g) > 2:
            verts.append(g[1:-1])
            owner.append(np.full(len(g) - 2, i))
            pos.append(np.arange(1, len(g) - 1))
    splits: dict[int, list[tuple[int, int]]] = {}
    if verts and len(loose):
        verts, owner, pos = np.vstack(verts), np.concatenate(owner), np.concatenate(pos)
        dist, idx = cKDTree(verts).query(xy[loose], distance_upper_bound=tee_m)
        for node, d, k in zip(loose, dist, idx):
            if np.isfinite(d):
                splits.setdefault(int(owner[k]), []).append((int(pos[k]), int(node)))

    rows = []
    attrs = m.drop(columns=["geometry"]).reset_index(drop=True)
    for i, g in enumerate(geoms):
        u, v = node_of_end[2 * i], node_of_end[2 * i + 1]
        cuts = sorted(splits.get(i, []))
        stops = [(0, u)] + cuts + [(len(g) - 1, v)]
        for (a, na), (b, nb) in zip(stops[:-1], stops[1:]):
            seg = g[a:b + 1]
            rows.append({"row": i, "u": na, "v": nb, "part_m": float(np.hypot(*np.diff(seg, axis=0).T).sum()),
                         "x0": seg[0, 0], "y0": seg[0, 1], "x1": seg[-1, 0], "y1": seg[-1, 1]})
    edges = pd.DataFrame(rows)
    edges = edges.join(attrs[["pipe_id", "PRESSURE_ZONE", "PIPE_SIZE_MM", "CRITICALITY"]], on="row")
    nodes = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1]}).rename_axis("node")
    return edges.reset_index(drop=True).rename_axis("edge"), nodes


def place_valves(valves: pd.DataFrame, edges: pd.DataFrame) -> pd.DataFrame:
    """Each valve as a cut between one pipe part (``edge``) and its nearer end ``node``."""
    v = valves[valves["geometry"].notna()].copy()
    pt = np.array([[json.loads(g)["x"], json.loads(g)["y"]] for g in v["geometry"]])
    v["x"], v["y"] = to_metres(pt[:, 0], pt[:, 1])
    v["pipe_id"] = pd.to_numeric(v["REL_WATMAINID"], errors="coerce")
    closed = [v[c].astype(str).str.upper().eq("CLOSED") for c in ("STATUS", "INTENDED_OPERATING_POSITION")]
    v["closed"] = closed[0] | closed[1]
    by_pipe = edges.reset_index().groupby("pipe_id")
    out = []
    for vid, x, y, pid, closed in zip(v["WATVALVEID"], v["x"], v["y"], v["pipe_id"], v["closed"]):
        if pid not in by_pipe.groups:
            continue
        parts = edges.loc[by_pipe.groups[pid]]
        d0 = np.hypot(parts["x0"] - x, parts["y0"] - y)
        d1 = np.hypot(parts["x1"] - x, parts["y1"] - y)
        near = np.minimum(d0, d1)
        e = near.idxmin()
        node = parts.at[e, "u"] if d0[e] <= d1[e] else parts.at[e, "v"]
        out.append({"valve_id": vid, "edge": e, "node": int(node), "closed": bool(closed), "offset_m": float(near[e])})
    return pd.DataFrame(out)


def segments(edges: pd.DataFrame, nodes: pd.DataFrame, valves: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """Segment id per edge and per node, and the open valves joining two segments.

    Elements are edges (0..E-1) and nodes (E..E+N-1). Each edge touches its two end nodes unless
    a valve sits between them; segments are the connected parts of what is left.
    """
    E, N = len(edges), len(nodes)
    cut = set(zip(valves["edge"], valves["node"]))
    ends = [(e, n) for e, n in zip(range(E), edges["u"])] + [(e, n) for e, n in zip(range(E), edges["v"])]
    keep = [(e, n) for e, n in ends if (e, n) not in cut]
    a = np.array([e for e, _ in keep]), np.array([E + n for _, n in keep])
    g = coo_matrix((np.ones(len(keep)), a), shape=(E + N, E + N))
    _, label = connected_components(g, directed=False)
    seg_edge = pd.Series(label[:E], index=edges.index, name="segment")
    seg_node = pd.Series(label[E:], index=nodes.index, name="segment")
    links = valves.assign(a=seg_edge[valves["edge"]].to_numpy(), b=seg_node[valves["node"]].to_numpy())
    links = links[links["a"] != links["b"]]
    return seg_edge, seg_node, links


class Isolation:
    """The segment graph, ready to answer "what is shut off if these segments are closed?"."""

    def __init__(self, seg_edge: pd.Series, links: pd.DataFrame, weights: pd.DataFrame,
                 edge_zone: pd.Series | None = None):
        S = int(max(seg_edge.max(), links["a"].max(), links["b"].max())) + 1  # junction-only segments too
        self.w = weights.groupby(seg_edge.to_numpy()).sum().reindex(range(S), fill_value=0)
        self.W = self.w.to_numpy()
        self.length = self.w["length_m"].to_numpy()
        open_links = links[~links["closed"]]
        pairs = np.unique(np.sort(open_links[["a", "b"]].to_numpy(), axis=1), axis=0)
        if edge_zone is not None:
            # A pressure zone has its own supply, so links between zones (pressure reducing valves,
            # boosters) do not carry it: keep only links inside one zone.
            z = (pd.DataFrame({"seg": seg_edge.to_numpy(), "zone": edge_zone.astype(str).to_numpy(),
                               "len": weights["length_m"].to_numpy()})
                 .groupby(["seg", "zone"])["len"].sum().reset_index()
                 .sort_values(["seg", "len", "zone"], kind="stable").drop_duplicates("seg", keep="last").set_index("seg")["zone"])
            label = z.reindex(range(S)).to_numpy()
            same = (label[pairs[:, 0]] == label[pairs[:, 1]]) | pd.isna(label[pairs[:, 0]]) | pd.isna(label[pairs[:, 1]])
            pairs = pairs[same]
        self.adj = coo_matrix((np.ones(2 * len(pairs)), (np.r_[pairs[:, 0], pairs[:, 1]], np.r_[pairs[:, 1], pairs[:, 0]])),
                              shape=(S, S)).tocsr()
        _, self.zone = connected_components(self.adj, directed=False)
        self.S = S

    def close(self, closed) -> tuple[np.ndarray, int]:
        """Totals shut off when ``closed`` segments are isolated, and how many other segments lose supply."""
        closed = np.atleast_1d(closed)
        out = self.W[closed].sum(axis=0)
        members = np.flatnonzero(np.isin(self.zone, self.zone[closed]))
        keep = members[~np.isin(members, closed)]
        if len(keep) == 0:
            return out, 0
        _, lab = connected_components(self.adj[keep][:, keep], directed=False)
        lost = np.zeros(len(keep), dtype=bool)
        for z in np.unique(self.zone[keep]):  # each pressure zone keeps its largest remaining part
            inz = self.zone[keep] == z
            main = np.bincount(lab[inz], weights=self.length[keep][inz]).argmax()
            lost |= inz & (lab != main)
        return out + self.W[keep[lost]].sum(axis=0), int(lost.sum())


def consequences(seg_edge: pd.Series, links: pd.DataFrame, weights: pd.DataFrame,
                 edge_zone: pd.Series | None = None) -> pd.DataFrame:
    """For every segment, what closing it shuts off: its own load plus anything cut off from supply.

    ``weights`` holds one row per edge with additive columns (customers, hydrants, length). The
    supply side of each pressure zone (``edge_zone``, or else each connected part) is the remaining
    part with the most pipe length.
    """
    iso = Isolation(seg_edge, links, weights, edge_zone)
    cols = list(iso.w.columns)
    rows, cut = [], []
    for s in range(iso.S):
        tot, n = iso.close(s)
        rows.append(tot)
        cut.append(n)
    res = pd.DataFrame(rows, columns=[f"{c}_out" for c in cols]).rename_axis("segment")
    for c in cols:
        res[f"own_{c}"] = iso.w[c].to_numpy()
    res["segments_cut_off"] = cut
    res["zone"] = iso.zone
    res["valves"] = pd.Series(np.r_[links["a"], links["b"]]).value_counts().reindex(range(iso.S), fill_value=0).to_numpy()
    return res


def edge_weights(edges: pd.DataFrame, services: pd.DataFrame, hydrants: pd.DataFrame) -> pd.DataFrame:
    """Customers (active address services), hydrants and metres per pipe part, split by length within a pipe."""
    svc = services[(services["STATUS"].astype(str).str.upper() == "ACTIVE")
                   & (services["CATEGORY"].astype(str).str.upper() == "ADDRESS")]
    cust = pd.to_numeric(svc["REL_WATERMAINID"], errors="coerce").value_counts()
    hyd = hydrants[hydrants["STATUS"].astype(str).str.upper() == "IN SERVICE"]
    hyd = pd.to_numeric(hyd["REL_WATMAINID"], errors="coerce").value_counts()
    share = edges["part_m"] / edges.groupby("pipe_id")["part_m"].transform("sum").replace(0, np.nan)
    share = share.fillna(1 / edges.groupby("pipe_id")["part_m"].transform("size"))
    return pd.DataFrame({
        "customers": edges["pipe_id"].map(cust).fillna(0) * share,
        "hydrants": edges["pipe_id"].map(hyd).fillna(0) * share,
        "length_m": edges["part_m"],
    }, index=edges.index)


def pipe_consequence(edges: pd.DataFrame, seg_edge: pd.Series, cons: pd.DataFrame) -> pd.DataFrame:
    """Per pipe: the worst segment any of its parts sits in (a break anywhere on it closes that segment)."""
    per_edge = cons.loc[seg_edge.to_numpy()].reset_index().assign(pipe_id=edges["pipe_id"].to_numpy())
    per_edge["criticality"] = pd.to_numeric(edges["CRITICALITY"], errors="coerce").to_numpy()
    per_edge["diameter_mm"] = pd.to_numeric(edges["PIPE_SIZE_MM"], errors="coerce").to_numpy()
    # Worst = most customers, then most hydrants, then most main shut off; stable so any tie left is
    # settled by network order, the same on every numpy.
    worst = ["customers_out", "hydrants_out", "length_m_out"]
    return ranked(per_edge, worst, ascending=True).groupby("pipe_id").last()


def valve_failure(seg_edge: pd.Series, links: pd.DataFrame, cons: pd.DataFrame, weights: pd.DataFrame,
                  edge_zone: pd.Series | None = None) -> pd.DataFrame:
    """For each open valve: customers out if it will not close when a segment next to it is isolated.

    Isolation then spreads to the segment on the valve's other side, so both are closed together.
    ``extra_customers`` is the rise over the worse of the two normal isolations.
    """
    iso = Isolation(seg_edge, links, weights, edge_zone)
    k = list(iso.w.columns).index("customers")
    rows = []
    for vid, a, b in links.loc[~links["closed"], ["valve_id", "a", "b"]].itertuples(index=False):
        tot, _ = iso.close([a, b])
        normal = max(cons.at[a, "customers_out"], cons.at[b, "customers_out"])
        # With unknown supply points, the "largest remaining part" can switch sides when more is closed;
        # a wider shutdown never serves fewer customers, so it is at least the normal one.
        stuck = max(tot[k], normal)
        rows.append({"valve_id": vid, "segment_a": a, "segment_b": b, "customers_if_stuck": stuck,
                     "extra_customers": stuck - normal})
    return ranked(pd.DataFrame(rows), ["extra_customers", "customers_if_stuck", "valve_id"],
                  ascending=[False, False, True]).reset_index(drop=True)
