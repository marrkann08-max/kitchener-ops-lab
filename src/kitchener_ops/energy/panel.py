"""How well can open data pin down how much gas use follows the weather?

Kitchener's own facilities share one weather record, so the slope from them rests on one
degree-day value per year: any city-wide change in those years (a post-COVID rebound in use,
a price spike) is indistinguishable from weather. Ontario's municipal energy file gives the
same facilities in hundreds of cities, which saw different winters in the same year. With
facility and year effects, the slope then comes only from how a city's winter differed from
the province's that year, and standard errors can be clustered by weather station.

``fe_fit`` is a fixed-effects regression of log energy on log degree days with errors
clustered by station and a wild cluster bootstrap (Webb six-point weights) interval.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .benchmark import WATER, YEARS, peer_group

MAX_STATION_KM = 30.0
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])


def _km(lat, lon) -> np.ndarray:
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return np.c_[lon * 111.32 * np.cos(np.radians(44.0)), lat * 110.57]


def station_years(monthly: pd.DataFrame, min_days: int = 25) -> pd.DataFrame:
    """Yearly degree days for station-years with all 12 months well observed."""
    ok = monthly[monthly["DAYS_WITH_VALID_MEAN_TEMP"] >= min_days]
    g = ok.groupby(["CLIMATE_IDENTIFIER", "LOCAL_YEAR"]).agg(
        months=("LOCAL_MONTH", "nunique"), hdd=("HEATING_DEGREE_DAYS", "sum"), cdd=("COOLING_DEGREE_DAYS", "sum"),
        lat=("LATITUDE", "first"), lon=("LONGITUDE", "first"))
    return g[g["months"] == 12].drop(columns="months").reset_index().rename(
        columns={"CLIMATE_IDENTIFIER": "station", "LOCAL_YEAR": "year"})


def city_degree_days(places: pd.DataFrame, monthly: pd.DataFrame, years=YEARS,
                     max_km: float = MAX_STATION_KM) -> pd.DataFrame:
    """Each city's degree days by year, from one station complete in every year.

    Keeping one station per city stops a change of station from looking like a change in
    weather.
    """
    sy = station_years(monthly)
    sy = sy[sy["year"].isin(list(years))]
    full = sy.groupby("station").filter(lambda g: g["year"].nunique() == len(list(years)))
    stations = full.drop_duplicates("station")
    p = places.dropna(subset=["lat", "lon"])
    if stations.empty or p.empty:
        return pd.DataFrame(columns=["city", "station", "km", "year", "hdd", "cdd"])
    d, i = cKDTree(_km(stations["lat"], stations["lon"])).query(_km(p["lat"], p["lon"]))
    near = p.assign(station=stations["station"].to_numpy()[i], km=d)[["city", "station", "km"]]
    near = near[near["km"] <= max_km]
    return near.merge(full[["station", "year", "hdd", "cdd"]], on="station")


def panel(ontario: pd.DataFrame, places: pd.DataFrame, monthly: pd.DataFrame, years=YEARS) -> pd.DataFrame:
    """Municipal building-years (water sites left out) with their city's degree days and station."""
    e = ontario[ontario["year"].isin(list(years))].copy()
    e["city_key"] = e["city"].astype(str).str.strip().str.upper()
    e = e.merge(city_degree_days(places, monthly, years), left_on=["city_key", "year"], right_on=["city", "year"],
                suffixes=("", "_dd"))
    e["facility_key"] = e["organization"].astype(str).str.strip() + "|" + e["pm_property_id"].astype(str)
    return e[peer_group(e["property_type"], e["facility"]) != WATER]


def fe_fit(df: pd.DataFrame, energy: str, driver: str, cluster: str, year_effects: bool = True,
           facility: str = "facility_key", min_years: int = 3, n_boot: int = 999, seed: int = 0) -> dict:
    """Log-log slope with facility (and optionally year) effects, clustered errors and a wild bootstrap interval."""
    g = df[(df[energy] > 0) & (df[driver] > 0)].copy()
    g = g[g.groupby(facility)["year"].transform("nunique") >= min_years]
    nan = {"slope": np.nan, "se_conventional": np.nan, "se_clustered": np.nan, "low": np.nan, "high": np.nan,
           "rows": len(g), "facilities": g[facility].nunique(), "clusters": g[cluster].nunique()}
    if g[cluster].nunique() < 3 or g["year"].nunique() < 2:
        return nan
    g["ly"], g["lx"] = np.log(g[energy]), np.log(g[driver])
    cols = ["ly", "lx"]
    if year_effects:
        for t in sorted(g["year"].unique())[1:]:
            g[f"y{t}"] = (g["year"] == t).astype(float)
            cols.append(f"y{t}")
    d = g[cols] - g.groupby(facility)[cols].transform("mean")
    X, Y = d.drop(columns="ly").to_numpy(), d["ly"].to_numpy()
    if np.linalg.matrix_rank(X) < X.shape[1]:
        return nan
    inv = np.linalg.inv(X.T @ X)
    b = inv @ X.T @ Y
    e = Y - X @ b
    groups = pd.factorize(g[cluster])[0]
    n_groups, n, k = groups.max() + 1, len(Y), X.shape[1]
    dof = max(n - k - g[facility].nunique(), 1)
    adj = n_groups / (n_groups - 1) * (n - 1) / dof

    def clustered(resid):
        scores = np.zeros((n_groups, k))
        np.add.at(scores, groups, X * resid[:, None])
        return adj * inv @ (scores.T @ scores) @ inv

    se = float(np.sqrt(clustered(e)[0, 0]))
    rng = np.random.default_rng(seed)
    t = []
    for _ in range(n_boot):
        yb = X @ b + e * rng.choice(WEBB, n_groups)[groups]
        bb = inv @ X.T @ yb
        t.append((bb[0] - b[0]) / np.sqrt(clustered(yb - X @ bb)[0, 0]))
    hi_t, lo_t = np.quantile(t, [0.975, 0.025])
    return {"slope": float(b[0]), "se_conventional": float(np.sqrt(e @ e / dof * inv[0, 0])), "se_clustered": se,
            "low": float(b[0] - hi_t * se), "high": float(b[0] - lo_t * se), "rows": n,
            "facilities": g[facility].nunique(), "clusters": int(n_groups)}
