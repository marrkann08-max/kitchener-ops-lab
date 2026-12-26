"""Download whole ArcGIS FeatureServer layers as DataFrames.

ArcGIS returns at most ``maxRecordCount`` rows per request, so layers are read
page by page, ordered by object ID so that pages never overlap or skip rows.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable

import pandas as pd
import requests

USER_AGENT = "kitchener-ops-lab (open-data research; +https://github.com/marrkann08-max/kitchener-ops-lab)"


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def get_json(session: requests.Session, url: str, params: dict, retries: int = 4, timeout: int = 90) -> dict:
    """GET a JSON document, retrying network errors and ArcGIS error payloads with backoff."""
    for attempt in range(retries + 1):
        try:
            r = session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise RuntimeError(f"ArcGIS error from {url}: {data['error']}")
            return data
        except (requests.RequestException, RuntimeError, ValueError):
            if attempt == retries:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def layer_url(service_url: str, layer: int = 0) -> str:
    url = service_url.rstrip("/")
    return url if url.rsplit("/", 1)[-1].isdigit() else f"{url}/{layer}"


def date_fields(meta: dict) -> list[str]:
    return [f["name"] for f in meta.get("fields", []) if f.get("type") == "esriFieldTypeDate"]


def fetch_layer(
    service_url: str,
    *,
    layer: int = 0,
    where: str = "1=1",
    geometry: bool = False,
    session: requests.Session | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> pd.DataFrame:
    """Download every row of a layer.

    Date fields (epoch milliseconds in ArcGIS) become UTC timestamps. With ``geometry=True``
    each row gets a ``geometry`` column holding its ArcGIS JSON geometry in WGS84.
    """
    session = session or make_session()
    url = layer_url(service_url, layer)
    meta = get_json(session, url, {"f": "json"})
    oid = meta.get("objectIdField") or "OBJECTID"
    page = int(meta.get("maxRecordCount") or 1000)
    total = get_json(session, f"{url}/query", {"where": where, "returnCountOnly": "true", "f": "json"})["count"]

    rows: list[dict] = []
    while len(rows) < total:
        params = {
            "where": where,
            "outFields": "*",
            "orderByFields": f"{oid} ASC",
            "resultOffset": len(rows),
            "resultRecordCount": page,
            "returnGeometry": "true" if geometry else "false",
            "f": "json",
        }
        if geometry:
            params["outSR"] = 4326
        feats = get_json(session, f"{url}/query", params).get("features", [])
        if not feats:
            break
        for f in feats:
            row = dict(f["attributes"])
            if geometry:
                row["geometry"] = json.dumps(f.get("geometry")) if f.get("geometry") else None
            rows.append(row)
        if progress:
            progress(len(rows), total)

    df = pd.DataFrame(rows)
    if len(df) != total:
        raise RuntimeError(f"{url}: expected {total} rows, got {len(df)}")
    if not df.empty and df[oid].duplicated().any():
        raise RuntimeError(f"{url}: duplicate {oid} values across pages")
    for name in date_fields(meta):
        if name in df:
            df[name] = pd.to_datetime(df[name], unit="ms", utc=True, errors="coerce")
    return df
