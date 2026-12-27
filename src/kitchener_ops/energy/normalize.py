"""Restate yearly facility energy at normal weather.

The public data is yearly, so weather enters as each year's heating and cooling degree
days. Those are the same for every facility in a year, so the weather effect is learnt
from only a handful of years and is confounded with anything else that hit every
facility that year. 2021 is left out of the fit for that reason: COVID closures were
still lowering use.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

KWH_TO_GJ = 0.0036
NORMAL_YEARS = range(1996, 2026)  # 30-year normal
EXCLUDE_FROM_FIT = (2021,)


def degree_days(daily_weather: pd.DataFrame) -> pd.DataFrame:
    """Heating and cooling degree days (base 18 °C) per calendar year, with the share of days reported."""
    w = daily_weather.assign(year=pd.to_datetime(daily_weather["LOCAL_DATE"]).dt.year)
    g = w.groupby("year")
    days = g.size()
    out = pd.DataFrame({
        "hdd": g["HEATING_DEGREE_DAYS"].sum(min_count=1),
        "cdd": g["COOLING_DEGREE_DAYS"].sum(min_count=1),
        "coverage": g["HEATING_DEGREE_DAYS"].count() / days,
    })
    # Scale up for missing days so a gap does not look like a mild year.
    out[["hdd", "cdd"]] = out[["hdd", "cdd"]].div(out["coverage"].where(out["coverage"] > 0), axis=0)
    return out


def normal(dd: pd.DataFrame, years=NORMAL_YEARS) -> dict[str, float]:
    sub = dd.loc[dd.index.isin(list(years))]
    return {"hdd": float(sub["hdd"].mean()), "cdd": float(sub["cdd"].mean())}


@dataclass
class Elasticity:
    value: float
    se: float  # conventional; too small, because every facility shares each year's weather
    n: int
    years: int = 0  # distinct weather values behind the slope


def fit_elasticity(df: pd.DataFrame, energy: str, driver: str, group: str = "pm_property_id",
                   exclude_years=EXCLUDE_FROM_FIT, min_years: int = 3) -> Elasticity:
    """Log-log slope of ``energy`` on ``driver`` within facilities (facility fixed effects)."""
    g = df[(df[energy] > 0) & (df[driver] > 0) & ~df["year"].isin(exclude_years)].copy()
    g = g[g.groupby(group)["year"].transform("nunique") >= min_years]
    if g.empty:
        return Elasticity(float("nan"), float("nan"), 0, 0)
    g["ly"], g["lx"] = np.log(g[energy]), np.log(g[driver])
    dm = g[["ly", "lx"]] - g.groupby(group)[["ly", "lx"]].transform("mean")
    sxx = float((dm["lx"] ** 2).sum())
    beta = float((dm["lx"] * dm["ly"]).sum() / sxx)
    dof = max(len(g) - g[group].nunique() - 1, 1)
    se = float(np.sqrt(((dm["ly"] - beta * dm["lx"]) ** 2).sum() / dof / sxx))
    return Elasticity(beta, se, len(g), int(g["year"].nunique()))


def weather_normalize(energy: pd.DataFrame, daily_weather: pd.DataFrame, fit_on: pd.Series | None = None,
                      gas_elasticity: float | None = None) -> tuple[pd.DataFrame, dict]:
    """Add weather-normalized gas, electricity and site energy (GJ) to each facility-year.

    ``fit_on`` marks the rows used to estimate the weather sensitivities (for example
    buildings only, since pumping energy does not follow the weather). ``gas_elasticity``
    replaces the fitted gas slope, for sensitivity checks. Fuel other than grid electricity
    and gas (site energy minus both) is kept as reported.
    """
    dd = degree_days(daily_weather)
    norm = normal(dd)
    e = energy.merge(dd[["hdd", "cdd"]], left_on="year", right_index=True, how="left")
    fit = e if fit_on is None else e[fit_on.to_numpy()]
    gas = fit_elasticity(fit, "natural_gas_gj", "hdd")
    elec = fit_elasticity(fit, "electricity_kwh", "cdd")
    e["elec_gj"] = e["electricity_kwh"].fillna(0) * KWH_TO_GJ
    e["gas_gj"] = e["natural_gas_gj"].fillna(0)
    e["other_gj"] = (e["site_energy_gj"] - e["elec_gj"] - e["gas_gj"]).clip(lower=0)
    gas_slope = gas.value if gas_elasticity is None else gas_elasticity
    e["gas_norm_gj"] = e["gas_gj"] * (norm["hdd"] / e["hdd"]) ** gas_slope
    e["elec_norm_gj"] = e["elec_gj"] * (norm["cdd"] / e["cdd"]) ** elec.value
    e["site_norm_gj"] = e["gas_norm_gj"] + e["elec_norm_gj"] + e["other_gj"]
    info = {"normal": norm, "gas": gas, "electricity": elec, "degree_days": dd}
    return e, info
