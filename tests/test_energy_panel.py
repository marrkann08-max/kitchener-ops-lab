import numpy as np
import pandas as pd
import pytest

from kitchener_ops.energy.panel import city_degree_days, fe_fit, panel, station_years


def monthly(stations, years=(2022, 2023, 2024, 2025), seed=0):
    """Twelve months per station-year; each station's winter differs from the province's by its own noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for sid, (lat, lon) in stations.items():
        for y in years:
            yearly = 3800 * rng.lognormal(0, 0.06)
            for m in range(1, 13):
                rows.append({"CLIMATE_IDENTIFIER": sid, "LATITUDE": lat, "LONGITUDE": lon, "LOCAL_YEAR": y, "LOCAL_MONTH": m,
                             "HEATING_DEGREE_DAYS": yearly / 12, "COOLING_DEGREE_DAYS": 20.0, "DAYS_WITH_VALID_MEAN_TEMP": 30})
    return pd.DataFrame(rows)


def ontario_panel(beta=0.7, n_cities=30, per_city=5, seed=1):
    rng = np.random.default_rng(seed)
    stations = {f"S{i}": (43 + i * 0.3, -80.0) for i in range(n_cities)}
    places = pd.DataFrame({"city": [f"C{i}" for i in range(n_cities)], "lat": [v[0] for v in stations.values()],
                           "lon": -80.0})
    m = monthly(stations)
    dd = city_degree_days(places, m)
    shock = {2022: 1.0, 2023: 0.9, 2024: 1.1, 2025: 1.05}  # province-wide, unrelated to weather
    rows = []
    for _, r in dd.iterrows():
        for f in range(per_city):
            base = 1000 * (1 + f)
            rows.append({"organization": f"Town {r.city}", "pm_property_id": str(f), "facility": f"Hall {f}",
                         "property_type": "Office", "city": r.city, "year": r.year,
                         "natural_gas_gj": base * (r.hdd / 3800) ** beta * shock[r.year] * rng.lognormal(0, 0.01)})
    return pd.DataFrame(rows), places, m


def test_station_years_need_twelve_good_months():
    m = monthly({"A": (43.4, -80.5)})
    m.loc[(m["LOCAL_YEAR"] == 2023) & (m["LOCAL_MONTH"] == 2), "DAYS_WITH_VALID_MEAN_TEMP"] = 10
    assert set(station_years(m)["year"]) == {2022, 2024, 2025}


def test_city_takes_one_station_complete_every_year():
    stations = {"near_gappy": (43.40, -80.50), "far_full": (43.50, -80.50)}
    m = monthly(stations)
    m = m[~((m["CLIMATE_IDENTIFIER"] == "near_gappy") & (m["LOCAL_YEAR"] == 2024))]
    dd = city_degree_days(pd.DataFrame({"city": ["K"], "lat": [43.41], "lon": [-80.5]}), m)
    assert set(dd["station"]) == {"far_full"} and len(dd) == 4


def test_year_effects_recover_the_slope_despite_a_province_wide_shock():
    energy, places, m = ontario_panel(beta=0.7)
    p = panel(energy, places, m)
    with_fe = fe_fit(p, "natural_gas_gj", "hdd", "station", year_effects=True, n_boot=99)
    without = fe_fit(p, "natural_gas_gj", "hdd", "station", year_effects=False, n_boot=99)
    assert with_fe["slope"] == pytest.approx(0.7, abs=0.05)
    assert with_fe["low"] < 0.7 < with_fe["high"]
    assert abs(without["slope"] - 0.7) > abs(with_fe["slope"] - 0.7)  # the shock leaks into the slope


def test_too_few_clusters_returns_nan():
    energy, places, m = ontario_panel(n_cities=2)
    out = fe_fit(panel(energy, places, m), "natural_gas_gj", "hdd", "station", n_boot=9)
    assert np.isnan(out["slope"])


def test_weather_check_has_three_fits():
    from kitchener_ops.energy.report import weather_check

    energy, places, m = ontario_panel()
    wc = weather_check(panel(energy, places, m), n_boot=19)
    assert len(wc) == 3 and np.isnan(wc.iloc[0]["slope"])  # no Kitchener rows in the synthetic file
    assert wc.iloc[2]["slope"] == pytest.approx(0.7, abs=0.05)
