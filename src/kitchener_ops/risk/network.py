"""The water main network as a table of pipes, and main breaks as dated, located events."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

# Metres per degree near Kitchener (43.45° N), for a local flat projection.
M_PER_DEG_LAT = 111_132.0
M_PER_DEG_LON = 111_320.0 * np.cos(np.radians(43.45))


def naive(dates: pd.Series) -> pd.Series:
    """Drop the UTC label from ArcGIS date-only fields (they hold calendar dates)."""
    return dates.dt.tz_localize(None) if dates.dt.tz is not None else dates


def to_metres(lon, lat) -> tuple[np.ndarray, np.ndarray]:
    return np.asarray(lon, float) * M_PER_DEG_LON, np.asarray(lat, float) * M_PER_DEG_LAT


def path_centre(geometry: str | None) -> tuple[float, float]:
    """Mean vertex of an ArcGIS polyline (JSON with ``paths``), as (lon, lat)."""
    if not isinstance(geometry, str) or not geometry:
        return (np.nan, np.nan)
    pts = [p for path in json.loads(geometry).get("paths", []) for p in path]
    if not pts:
        return (np.nan, np.nan)
    a = np.asarray(pts, float)[:, :2]
    return tuple(a.mean(axis=0))


def point(geometry: str | None) -> tuple[float, float]:
    if not isinstance(geometry, str) or not geometry:
        return (np.nan, np.nan)
    g = json.loads(geometry)
    return (g.get("x", np.nan), g.get("y", np.nan))


def pipes(mains: pd.DataFrame) -> pd.DataFrame:
    """One row per current pipe with the attributes the risk model uses.

    Pipes without a length (no geometry) are dropped: risk is ranked per kilometre.
    """
    centre = np.array([path_centre(g) for g in mains["geometry"]]) if "geometry" in mains else np.full((len(mains), 2), np.nan)
    x, y = to_metres(centre[:, 0], centre[:, 1])
    out = pd.DataFrame({
        "pipe_id": mains["WATMAINID"].astype("int64"),
        "material": mains["MATERIAL"].fillna("UNKNOWN").str.upper().str.strip(),
        "diameter_mm": pd.to_numeric(mains["PIPE_SIZE_MM"], errors="coerce"),
        "length_m": mains["Shape__Length"].astype(float),
        "installed": naive(mains["INSTALLATION_DATE"]),
        "lined": (mains["LINED"] == "YES").astype(int),
        "pressure_zone": mains["PRESSURE_ZONE"].fillna("UNKNOWN"),
        "ownership": mains["OWNERSHIP"].fillna("UNKNOWN").str.upper(),
        "condition_score": mains["CONDITION_SCORE"].where(mains["CONDITION_SCORE"] >= 0),
        "x": x, "y": y,
    })
    # Pipes on the same road segment are renewed together. Segment 0 means unassigned:
    # those pipes stand alone.
    seg = pd.to_numeric(mains.get("ROADSEGMENTID", pd.Series(0, index=mains.index)), errors="coerce").fillna(0)
    out["segment"] = np.where(seg > 0, "R" + seg.astype("int64").astype(str), "P" + out["pipe_id"].astype(str))
    return out.dropna(subset=["length_m"]).drop_duplicates("pipe_id").reset_index(drop=True)


def main_breaks(breaks: pd.DataFrame, pipe_ids) -> pd.DataFrame:
    """Main (not service) breaks with their date, location and the current pipe they hit, if any."""
    b = breaks[breaks["BREAK_TYPE"] == "MAIN"]
    xy = np.array([point(g) for g in b["geometry"]]) if "geometry" in b else np.full((len(b), 2), np.nan)
    x, y = to_metres(xy[:, 0], xy[:, 1])
    date = naive(b["INCIDENT_DATE"])
    asset = pd.to_numeric(b["ASSETID"], errors="coerce").astype("Int64")
    out = pd.DataFrame({"date": date.to_numpy(), "asset_id": asset.to_numpy(), "x": x, "y": y})
    out["pipe_id"] = out["asset_id"].where(out["asset_id"].isin(set(pipe_ids)))
    return out.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


def street_names(breaks: pd.DataFrame) -> pd.Series:
    """Most common street recorded on breaks for each road segment, as ``R<id>`` -> name."""
    b = breaks.dropna(subset=["ROADSEGMENTID", "STREET"])
    b = b[(b["ROADSEGMENTID"] > 0) & (b["STREET"].str.strip().str.upper() != "NA")]
    names = b.groupby(b["ROADSEGMENTID"].astype("int64"))["STREET"].agg(lambda s: s.mode().iat[0])
    names.index = "R" + names.index.astype(str)
    return names.str.title()
