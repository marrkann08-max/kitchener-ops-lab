"""Environment and Climate Change Canada climate observations for Kitchener-Waterloo.

The airport weather station changed identifiers twice, so a long daily record is
stitched from three stations, preferring the newest station where they overlap.
"""
from __future__ import annotations

import pandas as pd
import requests

from .arcgis import get_json, make_session

API = "https://api.weather.gc.ca/collections"

# Region of Waterloo International Airport, oldest first.
DAILY_STATIONS = {
    "6149387": "WATERLOO WELLINGTON A",  # 1970-2003
    "6149388": "REGION OF WATERLOO INT'L AIRPORT",  # 2002-2011
    "6144239": "KITCHENER/WATERLOO",  # 2010-present
}
HOURLY_STATION = "6144239"


def fetch_collection(collection: str, climate_id: str, session: requests.Session | None = None,
                     page: int = 10_000) -> pd.DataFrame:
    """Every observation from one station in an OGC API collection (climate-daily or climate-hourly)."""
    session = session or make_session()
    url = f"{API}/{collection}/items"
    base = {"f": "json", "CLIMATE_IDENTIFIER": climate_id, "sortby": "LOCAL_DATE"}
    total = get_json(session, url, {**base, "resulttype": "hits"})["numberMatched"]
    rows: list[dict] = []
    while len(rows) < total:
        feats = get_json(session, url, {**base, "limit": page, "offset": len(rows)}).get("features", [])
        if not feats:
            break
        rows += [f["properties"] for f in feats]
    df = pd.DataFrame(rows)
    if len(df) != total:
        raise RuntimeError(f"{collection} {climate_id}: expected {total} rows, got {len(df)}")
    df["LOCAL_DATE"] = pd.to_datetime(df["LOCAL_DATE"])
    if df["LOCAL_DATE"].duplicated().any():
        raise RuntimeError(f"{collection} {climate_id}: duplicate timestamps")
    return df


def stitch_daily(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per day, taking each day from the newest station that has it.

    ``frames`` maps climate IDs to their daily observations, oldest station first.
    """
    parts = []
    for rank, (climate_id, df) in enumerate(frames.items()):
        parts.append(df.assign(CLIMATE_IDENTIFIER=climate_id, _rank=rank))
    allrows = pd.concat(parts, ignore_index=True)
    allrows = allrows.sort_values(["LOCAL_DATE", "_rank"]).drop_duplicates("LOCAL_DATE", keep="last")
    return allrows.drop(columns="_rank").reset_index(drop=True)


def fetch_daily(session: requests.Session | None = None) -> pd.DataFrame:
    session = session or make_session()
    return stitch_daily({cid: fetch_collection("climate-daily", cid, session) for cid in DAILY_STATIONS})


def fetch_hourly(session: requests.Session | None = None) -> pd.DataFrame:
    return fetch_collection("climate-hourly", HOURLY_STATION, session)


MONTHLY_FIELDS = ("CLIMATE_IDENTIFIER,STATION_NAME,LATITUDE,LONGITUDE,LOCAL_YEAR,LOCAL_MONTH,"
                  "HEATING_DEGREE_DAYS,COOLING_DEGREE_DAYS,DAYS_WITH_VALID_MEAN_TEMP")


def fetch_monthly_ontario(session: requests.Session | None = None, first_year: int = 2020,
                          last_year: int | None = None, page: int = 2000) -> pd.DataFrame:
    """Monthly degree days at every Ontario station, for comparing weather between cities."""
    import datetime as dt

    session = session or make_session()
    url = f"{API}/climate-monthly/items"
    last_year = last_year or dt.date.today().year
    rows: list[dict] = []
    for year in range(first_year, last_year + 1):
        base = {"f": "json", "PROVINCE_CODE": "ON", "LOCAL_YEAR": year, "properties": MONTHLY_FIELDS}
        total = get_json(session, url, {**base, "resulttype": "hits"})["numberMatched"]
        got: list[dict] = []
        while len(got) < total:
            feats = get_json(session, url, {**base, "limit": page, "offset": len(got)}).get("features", [])
            if not feats:
                break
            got += [f["properties"] for f in feats]
        if len(got) != total:
            raise RuntimeError(f"climate-monthly {year}: expected {total} rows, got {len(got)}")
        rows += got
    df = pd.DataFrame(rows)
    for c in ("LATITUDE", "LONGITUDE", "HEATING_DEGREE_DAYS", "COOLING_DEGREE_DAYS", "DAYS_WITH_VALID_MEAN_TEMP"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df
