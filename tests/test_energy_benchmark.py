import numpy as np
import pandas as pd
import pytest

from kitchener_ops.energy.benchmark import WATER, benchmark, facility_summary, peer_group, trends


def test_peer_groups():
    g = peer_group(pd.Series(["Heated Swimming Pool", "Other", "Wastewater Treatment Plant", "Restaurant"]),
                   pd.Series(["POOL", "KIWANIS PARK PUMP HOUSE", "PUMPING STATION 01", "BOATHOUSE"]))
    assert g.tolist() == ["Pools", WATER, WATER, "Other"]


def energy_rows():
    rows = []
    for pid, (ptype, area, site) in enumerate([
        ("Fire Station", 1000, 1000), ("Fire Station", 1000, 1200), ("Fire Station", 1000, 1400),
        ("Fire Station", 1000, 3000), ("Fire Station", 500, 600),
        ("Wastewater Treatment Plant", 100, 9000), ("Office", 1000, 900),
    ]):
        for y, growth in zip(range(2021, 2026), [0.5, 1.0, 1.05, 1.1025, 1.157625]):
            rows.append({"pm_property_id": pid, "facility": f"F{pid}", "property_type": ptype, "year": y,
                         "floor_area_m2": area, "site_norm_gj": site * growth, "gas_gj": site * growth / 2,
                         "site_energy_gj": site * growth})
    return pd.DataFrame(rows)


def test_benchmark_ranks_only_large_building_groups():
    s = benchmark(facility_summary(energy_rows()))
    fire = s[s.group == "Fire stations"]
    assert fire["ranked"].all() and len(fire) == 5
    assert not s.loc[s.group == WATER, "ranked"].any()
    assert not s.loc[s.group == "Offices", "ranked"].any()  # only one office
    worst = s.loc[fire["ratio_to_peers"].idxmax()]
    assert worst["facility"] == "F3"
    assert worst["ratio_to_peers"] == pytest.approx(2.5)  # 3.0 vs a peer median of 1.2 GJ/m2 (before growth)
    assert worst["excess_gj"] == pytest.approx((3.0 - 1.2) * 1000 * np.mean([1, 1.05, 1.1025, 1.157625]))
    assert not worst["check_data"]  # within 3x of peers and a steady floor area


def test_floor_area_change_is_flagged():
    rows = energy_rows()
    rows.loc[(rows.pm_property_id == 0) & (rows.year == 2025), "floor_area_m2"] = 2000
    s = benchmark(facility_summary(rows))
    assert s.loc[0, "check_data"]


def test_trend_is_yearly_percent_change_after_2021():
    t = trends(energy_rows())
    assert t.loc[0] == pytest.approx(0.05, abs=1e-9)  # 5% a year, the 2021 dip ignored


def test_suspect_facilities_set_no_benchmark():
    summary = pd.DataFrame({
        "facility": [f"F{i}" for i in range(6)], "group": "Fire stations",
        "eui": [1.0, 1.1, 1.2, 1.3, 1.4, 9.0], "floor_area_m2": 1000.0, "area_change": 0.0, "site_norm_gj": 0.0,
    })
    s = benchmark(summary, min_peers=5)
    assert s.loc[5, "check_data"]  # 9.0 is far outside the group
    assert s["peer_median_eui"].iloc[0] == pytest.approx(1.2)  # median of the five clean facilities, not of six
    assert np.isnan(s.loc[5, "excess_gj"])
