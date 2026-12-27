"""Compare each facility's weather-normalized energy intensity with similar City facilities."""
from __future__ import annotations

import numpy as np
import pandas as pd

PEER_GROUPS = {
    "Community Center and Social Meeting Hall": "Community centres and halls",
    "Social/Meeting Hall": "Community centres and halls",
    "Mixed Use Property": "Community centres and halls",
    "Heated Swimming Pool": "Pools",
    "Ice/Curling Rink": "Arenas and rinks",
    "Indoor Arena": "Arenas and rinks",
    "Fire Station": "Fire stations",
    "Office": "Offices",
    "Performing Arts": "Culture (arts, museums, libraries)",
    "Museum": "Culture (arts, museums, libraries)",
    "Library": "Culture (arts, museums, libraries)",
    "Parking": "Parking garages",
    "Vehicle Repair Services": "Works yards and repair",
    "Repair Services (Vehicle, Shoe, Locksmith, etc.)": "Works yards and repair",
    "Fitness Center/Health Club/Gym": "Fitness",
}
WATER = "Water and wastewater"
MIN_PEERS = 4
YEARS = range(2022, 2026)  # 2021 is left out: COVID closures were still lowering use


def peer_group(property_type: pd.Series, facility: pd.Series) -> pd.Series:
    water = property_type.str.contains("Wastewater|Water", case=False, na=False) | facility.str.contains(
        r"PUMP|SEWAGE|WASTEWATER", case=False, na=False)
    return property_type.map(PEER_GROUPS).fillna("Other").where(~water, WATER)


def facility_summary(e: pd.DataFrame, years=YEARS) -> pd.DataFrame:
    """One row per facility: mean normalized intensity over ``years`` and a floor-area check."""
    d = e[e["year"].isin(list(years))].copy()
    d["group"] = peer_group(d["property_type"], d["facility"])
    g = d.groupby("pm_property_id")
    out = pd.DataFrame({
        "facility": g["facility"].last().str.title(),
        "property_type": g["property_type"].last(),
        "group": g["group"].last(),
        "years": g["year"].nunique(),
        "floor_area_m2": g["floor_area_m2"].median(),
        "area_change": g["floor_area_m2"].max() / g["floor_area_m2"].min().replace(0, np.nan) - 1,
        "site_norm_gj": g["site_norm_gj"].mean(),
        "gas_share": g["gas_gj"].sum() / g["site_energy_gj"].sum().replace(0, np.nan),
    })
    out["eui"] = out["site_norm_gj"] / out["floor_area_m2"].where(out["floor_area_m2"] > 0)
    return out


def benchmark(summary: pd.DataFrame, min_peers: int = MIN_PEERS) -> pd.DataFrame:
    """Add each facility's peer median intensity, its ratio to it, and energy above it.

    Water and wastewater facilities, and groups with fewer than ``min_peers`` facilities,
    are not ranked: their energy depends on flow or use that floor area cannot capture.
    """
    s = summary.copy()
    eligible = (s["group"] != WATER) & (s["group"] != "Other") & s["eui"].notna()
    # Suspect data first: a floor area that moves between years, or an intensity more than three times
    # above or below a provisional group median. Suspect facilities set no benchmark and are not ranked.
    provisional = s["eui"].where(eligible).groupby(s["group"]).transform("median")
    far = (s["eui"] / provisional > 3) | (s["eui"] / provisional < 1 / 3)
    s["check_data"] = (s["area_change"] > 0.1) | (eligible & far)
    clean = eligible & ~s["check_data"]
    size = clean.groupby(s["group"]).transform("sum")
    rank = eligible & (size >= min_peers)
    s["peer_median_eui"] = s["eui"].where(clean & rank).groupby(s["group"]).transform("median")
    s["ratio_to_peers"] = s["eui"] / s["peer_median_eui"]
    s["excess_gj"] = ((s["eui"] - s["peer_median_eui"]).clip(lower=0) * s["floor_area_m2"]).where(rank & clean)
    s["ranked"] = rank
    return s


def trends(e: pd.DataFrame, years=YEARS, min_years: int = 3) -> pd.Series:
    """Yearly % change in weather-normalized site energy per facility (log-linear fit)."""
    d = e[e["year"].isin(list(years)) & (e["site_norm_gj"] > 0)]
    out = {}
    for pid, g in d.groupby("pm_property_id"):
        if g["year"].nunique() >= min_years:
            slope = np.polyfit(g["year"], np.log(g["site_norm_gj"]), 1)[0]
            out[pid] = float(np.expm1(slope))
    return pd.Series(out, name="trend_per_year", dtype=float)
