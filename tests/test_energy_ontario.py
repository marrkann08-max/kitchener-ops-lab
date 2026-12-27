import numpy as np
import pandas as pd

from kitchener_ops.energy.ontario import compare, facilities


def ontario(n_peers=40, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for org in range(n_peers):
        for y in (2022, 2023, 2024, 2025):
            rows.append({"organization": f"Town {org}", "pm_property_id": str(org), "facility": f"Station {org}",
                         "property_type": "Fire Station", "postal_code": "N1A 1A1" if org % 4 else "K1A 0A1",
                         "floor_area_m2": 1000.0, "site_energy_gj": 700 + 10 * org + rng.normal(0, 5), "year": y})
    for pid, gj in (("k1", 1200.0), ("k2", 650.0)):  # one well above the peers, one below
        for y in (2022, 2023, 2024, 2025):
            rows.append({"organization": "City of Kitchener", "pm_property_id": pid, "facility": f"FIRE {pid}",
                         "property_type": "Fire Station", "postal_code": "N2G 4G7", "floor_area_m2": 1000.0,
                         "site_energy_gj": gj, "year": y})
    rows.append({"organization": "Town 0", "pm_property_id": "w", "facility": "PUMP 1", "property_type": "Other",
                 "postal_code": "N1A", "floor_area_m2": 10.0, "site_energy_gj": 1e5, "year": 2024})
    return pd.DataFrame(rows)


def test_facilities_average_years_and_drop_water_and_other():
    f = facilities(ontario())
    assert len(f) == 42
    assert f.loc[("City of Kitchener", "k1"), "eui"] == 1.2


def test_compare_places_kitchener_against_regional_peers():
    groups, kit = compare(facilities(ontario()))
    g = groups.loc["Fire stations"]
    assert g["regional peers"] < 40  # other-region stations and the trimmed tails are not peers
    assert kit.loc["k1", "regional_percentile"] == 1.0 and kit.loc["k2", "regional_percentile"] == 0.0
    assert kit.loc["k2", "excess_gj"] == 0
    assert kit.loc["k1", "excess_gj"] == (1.2 - g["regional median"]) * 1000


def test_small_groups_are_not_compared():
    groups, kit = compare(facilities(ontario(n_peers=8)))
    assert groups.empty and kit["regional_percentile"].isna().all()
