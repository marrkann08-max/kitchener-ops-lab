"""Coordinates for the city names in Ontario's energy reports, from the Canadian Geographical Names Database.

Each facility in the provincial energy file has a free-text city. Each distinct name is
looked up once; the exact-name match with the most town-like feature type wins. Misspelt
names (a few percent) stay unmatched and are left out of comparisons that need weather.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from .arcgis import make_session

API = "https://geogratis.gc.ca/services/geoname/en/geonames.json"
ONTARIO = "35"
# Populated-place feature types, most town-like first.
POPULATED = ["CITY", "TOWN", "VILG", "MUN1", "MUN2", "UNP", "HAM", "LOCL", "COMM"]


def best_match(name: str, items: list[dict]) -> dict | None:
    """The exact-name populated place with the most town-like type, if any."""
    exact = [x for x in items if str(x.get("name", "")).upper() == name
             and x.get("concise", {}).get("code") in POPULATED]
    if not exact:
        return None
    return min(exact, key=lambda x: POPULATED.index(x["concise"]["code"]))


def lookup(name: str, session: requests.Session) -> dict:
    for attempt in range(3):
        try:
            r = session.get(API, params={"q": name, "province": ONTARIO}, timeout=60)
            r.raise_for_status()
            hit = best_match(name, r.json().get("items", []))
            if hit is None:
                return {"city": name}
            return {"city": name, "lat": hit["latitude"], "lon": hit["longitude"], "type": hit["concise"]["code"]}
        except (requests.RequestException, ValueError):
            if attempt == 2:
                raise
    raise AssertionError("unreachable")


def city_names(energy: pd.DataFrame) -> list[str]:
    return sorted(energy["city"].dropna().astype(str).str.strip().str.upper().unique())


def fetch(session: requests.Session | None = None, workers: int = 4) -> pd.DataFrame:
    """One row per city name in the downloaded Ontario municipal energy file."""
    from . import store  # the city list comes from another source

    session = session or make_session()
    names = city_names(store.load("ontario_municipal_energy"))
    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(lambda n: lookup(n, session), names))
    return pd.DataFrame(rows, columns=["city", "lat", "lon", "type"])
