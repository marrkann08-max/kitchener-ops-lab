"""Data contracts: what each source must look like for the models to be trusted.

Only the columns the pipeline reads are covered. Each rule names a column, its kind, the most
missing values tolerated and, where it helps, a plausible range. Ranges are generous: they are
meant to catch a renamed column, a change of units or a broken download, not to judge the City's
own sentinel values (such as -1 for "not recorded"). ``kops check`` runs every contract and
writes the result into the data quality report; ``check`` raises nothing, so a failing contract
is visible without stopping the other sources.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Col:
    name: str
    kind: str  # "number", "datetime" or "text"
    max_missing: float = 0.0
    lo: float | None = None
    hi: float | None = None
    unique: bool = False


@dataclass(frozen=True)
class Contract:
    columns: tuple[Col, ...]
    min_rows: int = 1


CONTRACTS: dict[str, Contract] = {
    "contact_centre_requests": Contract((
        Col("REQUESTID", "number", unique=True), Col("CREATE_DATE", "datetime", lo=2015, hi=2035),
        Col("REQUEST_TYPE", "text", 0.01), Col("CHANNEL", "text")), min_rows=100_000),
    "phone_queue_metrics": Contract((
        Col("date", "datetime", lo=2015, hi=2035), Col("queue", "text"),
        Col("calls_presented", "number", 0.02, 0, 5_000), Col("calls_handled", "number", 0.02, 0, 5_000),
        Col("calls_abandoned", "number", 0.02, 0, 5_000), Col("avg_handle_s", "number", 0.02, 1, 3_600),
        Col("avg_answer_s", "number", 0.02, 0, 7_200), Col("handled_within_sl", "number", 0.05, 0, 5_000)),
        min_rows=1_000),
    "water_main_breaks": Contract((
        Col("WATBREAKINCIDENTID", "number"), Col("INCIDENT_DATE", "datetime", lo=1970, hi=2035),
        Col("ASSETID", "number")), min_rows=2_000),
    "water_mains": Contract((
        Col("WATMAINID", "number"), Col("STATUS", "text"), Col("MATERIAL", "text"),
        Col("INSTALLATION_DATE", "datetime", 0.05, 1850, 2035), Col("PIPE_SIZE_MM", "number", 0, 0, 3_000),
        Col("CONDITION_SCORE", "number", 0.05, -1, 10), Col("PRESSURE_ZONE", "text"), Col("OWNERSHIP", "text"),
        Col("geometry", "text", 0.01)), min_rows=10_000),
    "water_valves": Contract((
        Col("WATVALVEID", "number", unique=True), Col("REL_WATMAINID", "number"), Col("STATUS", "text"),
        Col("INTENDED_OPERATING_POSITION", "text", 0.05)), min_rows=5_000),
    "water_service_pipes": Contract((
        Col("REL_WATERMAINID", "number", 0.05), Col("STATUS", "text"),
        Col("INSTALLATION_DATE", "datetime", 0.05, 1850, 2035)), min_rows=50_000),
    "water_hydrants": Contract((
        Col("WATHYDRANTID", "number", unique=True), Col("STATUS", "text"),
        Col("STATIC_PRESSURE_PSI", "number", 0.05, -1, 250)), min_rows=3_000),
    "facility_energy": Contract((
        Col("facility", "text"), Col("pm_property_id", "text"), Col("floor_area_m2", "number", 0.01, 0, 1e6),
        Col("site_energy_gj", "number", 0.02, 0, 1e6), Col("year", "number", 0, 2015, 2035)), min_rows=200),
    "facility_energy_2011_2020": Contract((
        Col("facility", "text"), Col("year", "number", 0, 2005, 2025),
        Col("intensity_ewh_per_hdd_sqft", "number", 0.1, 0, 10_000)), min_rows=300),
    "ontario_municipal_energy": Contract((
        Col("organization", "text"), Col("facility", "text"), Col("property_type", "text"),
        Col("floor_area_m2", "number", 0.01, 0, 1e7), Col("site_energy_gj", "number", 0.15),
        Col("year", "number", 0, 2015, 2035)), min_rows=20_000),
    "weather_daily": Contract((
        Col("LOCAL_DATE", "datetime", 0, 1950, 2035, unique=True), Col("MEAN_TEMPERATURE", "number", 0.05, -50, 45),
        Col("TOTAL_PRECIPITATION", "number", 0.05, 0, 300), Col("HEATING_DEGREE_DAYS", "number", 0.05, 0, 70)),
        min_rows=15_000),
    "weather_hourly": Contract((
        Col("LOCAL_DATE", "datetime", 0, 2000, 2035, unique=True), Col("TEMP", "number", 0.05, -50, 45)),
        min_rows=100_000),
    "ontario_climate_monthly": Contract((
        Col("CLIMATE_IDENTIFIER", "text"), Col("LOCAL_YEAR", "number", 0, 2015, 2035),
        Col("LOCAL_MONTH", "number", 0, 1, 12), Col("HEATING_DEGREE_DAYS", "number", 0.1, 0, 2_500)), min_rows=5_000),
    "ontario_places": Contract((
        Col("city", "text", unique=True), Col("lat", "number", 0.25, 41, 57), Col("lon", "number", 0.25, -96, -74)),
        min_rows=500),
    "roads": Contract((Col("ROADSEGMENTID", "number", unique=True), Col("STREET", "text", 0.05)), min_rows=3_000),
    "buildings_city_owned": Contract((Col("BUILDINGID", "number", unique=True),), min_rows=100),
    "traffic_collisions": Contract((Col("ACCIDENTDATE", "datetime", 0, 2000, 2035),), min_rows=1_000),
}


def _kind_ok(s: pd.Series, kind: str) -> bool:
    if kind == "number":
        return pd.api.types.is_numeric_dtype(s)
    if kind == "datetime":
        return pd.api.types.is_datetime64_any_dtype(s)
    return pd.api.types.is_string_dtype(s) or pd.api.types.is_object_dtype(s)


def check(name: str, df: pd.DataFrame) -> list[str]:
    """Every way ``df`` breaks its contract; an empty list means it passes."""
    contract = CONTRACTS.get(name)
    if contract is None:
        return [f"{name}: no contract"]
    problems = []
    if len(df) < contract.min_rows:
        problems.append(f"{len(df):,} rows, expected at least {contract.min_rows:,}")
    for c in contract.columns:
        if c.name not in df.columns:
            problems.append(f"{c.name}: missing")
            continue
        s = df[c.name]
        if not _kind_ok(s, c.kind):
            problems.append(f"{c.name}: {s.dtype}, expected {c.kind}")
            continue
        missing = float(s.isna().mean())
        if missing > c.max_missing:
            problems.append(f"{c.name}: {missing:.1%} missing, at most {c.max_missing:.0%} allowed")
        v = s.dropna()
        if c.kind == "datetime":
            v = v.dt.year
        if c.lo is not None and len(v) and v.min() < c.lo:
            problems.append(f"{c.name}: minimum {v.min():,.4g} below {c.lo:,.4g}")
        if c.hi is not None and len(v) and v.max() > c.hi:
            problems.append(f"{c.name}: maximum {v.max():,.4g} above {c.hi:,.4g}")
        if c.unique and not s.dropna().is_unique:
            problems.append(f"{c.name}: {int(s.dropna().duplicated().sum()):,} duplicate values")
    return problems
