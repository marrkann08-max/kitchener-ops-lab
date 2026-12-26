import numpy as np
import pandas as pd
import pytest

from kitchener_ops.energy.normalize import degree_days, fit_elasticity, normal, weather_normalize


def weather(hdd_by_year):
    rows = []
    for y, hdd in hdd_by_year.items():
        days = pd.date_range(f"{y}-01-01", f"{y}-12-31")
        rows.append(pd.DataFrame({
            "LOCAL_DATE": days, "HEATING_DEGREE_DAYS": hdd / len(days), "COOLING_DEGREE_DAYS": 200 / len(days),
        }))
    return pd.concat(rows, ignore_index=True)


def test_degree_days_scale_up_for_missing_days():
    w = weather({2020: 4000})
    w.loc[w.index[:30], "HEATING_DEGREE_DAYS"] = np.nan
    dd = degree_days(w)
    assert dd.loc[2020, "hdd"] == pytest.approx(4000, rel=1e-9)
    assert dd.loc[2020, "coverage"] < 1


def facilities(beta=0.8, years=(2021, 2022, 2023, 2024, 2025)):
    hdd = {2021: 3600, 2022: 4200, 2023: 3600, 2024: 3400, 2025: 4100}
    rows = []
    for f, base in enumerate([1000, 5000, 20000]):
        for y in years:
            gas = base * (hdd[y] / 4000) ** beta * (0.5 if y == 2021 else 1)  # 2021: closures
            rows.append({"pm_property_id": f, "year": y, "natural_gas_gj": gas, "electricity_kwh": base * 100,
                         "site_energy_gj": gas + base * 100 * 0.0036, "hdd": hdd[y], "cdd": 200})
    return pd.DataFrame(rows), hdd


def test_fit_elasticity_recovers_slope_and_ignores_2021():
    df, _ = facilities(beta=0.8)
    est = fit_elasticity(df, "natural_gas_gj", "hdd")
    assert est.value == pytest.approx(0.8, abs=1e-9)
    assert est.n == 12


def test_weather_normalize_removes_the_weather_signal():
    df, hdd = facilities(beta=0.8)
    w = weather({y: hdd.get(y, 4000) for y in range(1996, 2026)})
    out, info = weather_normalize(df.drop(columns=["hdd", "cdd"]), w)
    assert info["gas"].value == pytest.approx(0.8, abs=1e-6)
    later = out[out.year >= 2022]
    spread = later.groupby("pm_property_id")["gas_norm_gj"].agg(lambda s: s.max() / s.min())
    assert (spread < 1 + 1e-6).all()
    assert normal(info["degree_days"])["hdd"] > 0
    assert (out["other_gj"] >= 0).all()
