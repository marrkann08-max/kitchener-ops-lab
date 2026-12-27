import numpy as np
import pandas as pd

from kitchener_ops.energy.report import build_report


def inputs(seed=0):
    rng = np.random.default_rng(seed)
    hdd = {y: rng.uniform(3500, 4300) for y in range(1996, 2026)}
    days = pd.date_range("1996-01-01", "2025-12-31")
    per_day = [hdd[d.year] / (366 if d.is_leap_year else 365) for d in days]
    weather = pd.DataFrame({"LOCAL_DATE": days, "HEATING_DEGREE_DAYS": per_day,
                            "COOLING_DEGREE_DAYS": 200 / 365})
    rows = []
    types = ["Fire Station"] * 5 + ["Heated Swimming Pool"] * 4 + ["Office"] * 4 + ["Wastewater Treatment Plant"] * 3
    for pid, ptype in enumerate(types):
        area = rng.uniform(500, 5000)
        eui = {"Fire Station": 1.4, "Heated Swimming Pool": 2.0, "Office": 0.8}.get(ptype, 5.0) * rng.uniform(0.7, 1.4)
        for y in range(2021, 2026):
            gas = area * eui * 0.6 * (hdd[y] / 4000) ** 0.75
            kwh = area * eui * 0.4 / 0.0036
            rows.append({"pm_property_id": pid, "facility": f"FACILITY {pid}", "property_type": ptype, "year": y,
                         "floor_area_m2": area, "natural_gas_gj": gas, "electricity_kwh": kwh,
                         "site_energy_gj": gas + kwh * 0.0036})
    return pd.DataFrame(rows), weather


def test_energy_report_sections_and_recovered_weather_sensitivity():
    energy, weather = inputs()
    text, tables = build_report(energy, weather)
    assert {"energy_benchmark", "energy_by_year"} <= set(tables)
    for heading in ("## Method", "## City buildings, year by year", "## Peer groups", "## Largest energy above peers",
                    "## Rising fastest", "## Water and wastewater sites", "## Data to check", "## Limitations"):
        assert heading in text
    assert "gas rises 0.75%" in text
    assert "nan" not in text.lower()


def test_energy_report_adds_the_ontario_comparison():
    from test_energy_ontario import ontario

    energy, weather = inputs()
    text, tables = build_report(energy, weather, ontario())
    assert "## Against southwestern Ontario municipalities" in text
    assert "### Furthest above the regional median" in text
    assert {"energy_ontario_groups", "energy_ontario_facilities"} <= set(tables)
    assert "nan" not in text.lower()


def test_sensitivity_keeps_the_fitted_row_first():
    from kitchener_ops.energy.benchmark import WATER, peer_group
    from kitchener_ops.energy.report import sensitivity

    energy, weather = inputs()
    sens = sensitivity(energy, weather, peer_group(energy["property_type"], energy["facility"]) != WATER, 0.8)
    assert sens.index[0].endswith("(fitted)") and len(sens) == 4
    assert (sens["same top 10 as fitted"].iloc[0]) >= 1
