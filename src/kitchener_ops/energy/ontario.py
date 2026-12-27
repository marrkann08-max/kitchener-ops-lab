"""Benchmark Kitchener facilities against other Ontario municipalities' facilities.

Every Ontario municipality files the same yearly report, so the same property type can be
compared across hundreds of facilities instead of a handful inside one city. The comparison
uses reported (not weather-normalized) site energy over the same years. Peers come from
southwestern Ontario (postal codes starting with N), which shares Kitchener's weather closely
enough that the same years carry about the same heating load. Portfolio Manager's own
weather-normalized figure is missing for most municipalities, so it is not used here.
"""
from __future__ import annotations

import pandas as pd

from .benchmark import WATER, YEARS, peer_group

REGION = "N"  # southwestern Ontario postal codes
ORGANIZATION = "city of kitchener"
MIN_REGION_PEERS = 20
TRIM = (0.02, 0.98)  # drop the most extreme reported intensities in each group before taking medians


def facilities(ontario: pd.DataFrame, years=YEARS) -> pd.DataFrame:
    """One row per facility: mean site energy, median floor area and intensity over ``years``."""
    d = ontario[ontario["year"].isin(list(years)) & (ontario["floor_area_m2"] > 0) & (ontario["site_energy_gj"] > 0)].copy()
    d["region"] = d["postal_code"].astype(str).str.strip().str[:1].str.upper()
    d["group"] = peer_group(d["property_type"], d["facility"])
    d["kitchener"] = d["organization"].astype(str).str.strip().str.lower() == ORGANIZATION
    f = d.groupby(["organization", "pm_property_id"]).agg(
        facility=("facility", "last"), group=("group", "last"), region=("region", "last"), kitchener=("kitchener", "last"),
        site_gj=("site_energy_gj", "mean"), floor_area_m2=("floor_area_m2", "median"),
    )
    f["eui"] = f["site_gj"] / f["floor_area_m2"]
    return f[(f["group"] != WATER) & (f["group"] != "Other")]


def _trimmed(eui: pd.Series) -> pd.Series:
    lo, hi = eui.quantile(list(TRIM))
    return eui[eui.between(lo, hi)]


def compare(f: pd.DataFrame, region: str = REGION, min_peers: int = MIN_REGION_PEERS) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Kitchener against regional peers, by group and by facility.

    Returns (groups, kitchener facilities). A facility's percentile is the share of regional
    peers in its group with lower intensity; its excess is energy above the regional median.
    """
    peers_all = f[~f["kitchener"]]
    regional = peers_all[peers_all["region"] == region]
    kit = f[f["kitchener"]].copy()
    rows, pct, med = {}, {}, {}
    for g, k in kit.groupby("group"):
        peers = _trimmed(regional.loc[regional["group"] == g, "eui"])
        if len(peers) < min_peers:
            continue
        median = peers.median()
        rows[g] = {
            "regional peers": len(peers), "municipalities": peers.index.get_level_values(0).nunique(),
            "regional median": median, "regional p25": peers.quantile(0.25),
            "Ontario median": _trimmed(peers_all.loc[peers_all["group"] == g, "eui"]).median(),
            "Kitchener facilities": len(k), "Kitchener median": k["eui"].median(),
        }
        for i, v in k["eui"].items():
            pct[i], med[i] = (peers < v).mean(), median
    kit["regional_percentile"] = pd.Series(pct)
    kit["regional_median"] = pd.Series(med)
    kit["excess_gj"] = ((kit["eui"] - kit["regional_median"]).clip(lower=0) * kit["floor_area_m2"]).where(
        kit["regional_median"].notna())
    groups = pd.DataFrame(rows).T
    if len(groups):
        groups["excess GJ/yr"] = kit.groupby("group")["excess_gj"].sum().reindex(groups.index)
        groups["Kitchener GJ/yr"] = kit.groupby("group")["site_gj"].sum().reindex(groups.index)
        groups = groups.sort_values("Kitchener GJ/yr", ascending=False)
    return groups, kit.droplevel(0)
