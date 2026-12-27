"""City of Kitchener facility energy use, from Ontario's Broader Public Sector energy reporting.

Ontario publishes each year's reports as a spreadsheet covering every public body. We keep
the City of Kitchener's facilities, and separately every municipality's as peers, and give
the columns stable names.

Two formats exist:
- 2021 onward: one file per year with metered use per facility (electricity, gas, floor area).
- 2011-2020: one "normalized" workbook for municipalities, one sheet per year, with only
  weather-normalized energy intensity and greenhouse gas emissions.
"""
from __future__ import annotations

import io
import re

import pandas as pd
import requests

from .arcgis import get_json, make_session

PACKAGE = "https://data.ontario.ca/api/3/action/package_show"
DATASET_ID = "energy-use-and-greenhouse-gas-emissions-for-the-broader-public-sector"
ORGANIZATION = "City of Kitchener"
NORMALIZED_FILE = "normalized_bps_data_2011-2020_municipality_and_municipal_service_board.xlsx"
# 2021 onward only: the 2020 file in the same dataset still uses the older layout.
# French copies of the same files are skipped.
YEARLY_FILE = re.compile(r"^(202[1-9]|20[3-9]\d)_final(?!.*french).*\.xlsx$", re.IGNORECASE)

# Stable names for the 2021+ columns, matched by the start of the source header (units vary in encoding).
YEARLY_COLUMNS = {
    "Organization": "organization",
    "Property Name": "facility",
    "Primary Property Type": "property_type",
    "Portfolio Manager Property ID": "pm_property_id",
    "Address": "address",
    "Postal Code": "postal_code",
    "Property GFA": "floor_area_m2",
    "Number of Buildings": "buildings",
    "Electricity Use - Grid Purchase (kWh)": "electricity_kwh",
    "Natural Gas Use (GJ)": "natural_gas_gj",
    "Site Energy Use (GJ)": "site_energy_gj",
    "Source Energy Use (GJ)": "source_energy_gj",
}
# Present in the 2021+ files; filled with NaN if a file lacks them.
OPTIONAL_COLUMNS = {
    "Sector": "sector",
    "City": "city",
    "Weather Normalized Site Energy Use (GJ)": "site_energy_wn_gj",
}
NUMERIC = ["floor_area_m2", "electricity_kwh", "natural_gas_gj", "site_energy_gj", "source_energy_gj", "site_energy_wn_gj"]


def resources(session: requests.Session) -> list[dict]:
    return get_json(session, PACKAGE, {"id": DATASET_ID})["result"]["resources"]


def download(session: requests.Session, url: str) -> bytes:
    for attempt in range(5):
        try:
            r = session.get(url, timeout=180)
            r.raise_for_status()
            return r.content
        except requests.RequestException:
            if attempt == 4:
                raise
    raise AssertionError("unreachable")


def rename_yearly(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the columns we use, under stable names."""
    out = {}
    for prefix, name in {**YEARLY_COLUMNS, **OPTIONAL_COLUMNS}.items():
        match = next((c for c in df.columns if str(c).startswith(prefix)), None)
        if match is None and prefix in YEARLY_COLUMNS:
            raise KeyError(f"no column starting with {prefix!r}")
        out[name] = df[match] if match is not None else pd.Series(float("nan"), index=df.index)
    return pd.DataFrame(out, index=df.index)


def kitchener_only(df: pd.DataFrame, column: str = "Organization") -> pd.DataFrame:
    return df[df[column].astype(str).str.strip().str.lower() == ORGANIZATION.lower()]


def municipal_only(df: pd.DataFrame, column: str = "Sector") -> pd.DataFrame:
    return df[df[column].astype(str).str.strip().str.lower() == "municipal"]


def _yearly(keep, session: requests.Session | None = None) -> pd.DataFrame:
    session = session or make_session()
    frames = []
    for res in resources(session):
        m = YEARLY_FILE.match(res["url"].rsplit("/", 1)[-1])
        if not m:
            continue
        raw = pd.read_excel(io.BytesIO(download(session, res["url"])), sheet_name=0)
        df = rename_yearly(keep(raw))
        frames.append(df.assign(year=int(m.group(1)), source_file=res["url"].rsplit("/", 1)[-1]))
    if not frames:
        raise RuntimeError("no yearly energy files found")
    out = pd.concat(frames, ignore_index=True)
    for col in NUMERIC:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    text = ["organization", "facility", "property_type", "pm_property_id", "address", "postal_code", "sector", "city"]
    for col in text:  # mixed numbers and text in the source (postal codes, IDs) break parquet
        out[col] = out[col].where(out[col].isna(), out[col].astype(str).str.strip())
    return out.sort_values(["year", "organization", "facility"]).reset_index(drop=True)


def fetch_yearly(session: requests.Session | None = None) -> pd.DataFrame:
    """Metered energy use per City of Kitchener facility, 2021 onward."""
    return _yearly(kitchener_only, session)


def fetch_ontario_municipal(session: requests.Session | None = None) -> pd.DataFrame:
    """Metered energy use for every Ontario municipality's facilities, 2021 onward, as peers."""
    return _yearly(municipal_only, session)


def tidy_normalized_sheet(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """One 2011-2020 sheet -> facility, type, GHG and intensity columns."""
    cols = {str(c): c for c in df.columns}

    def pick(*keys):
        return next((cols[c] for c in cols if all(k.lower() in c.lower() for k in keys)), None)

    out = pd.DataFrame({
        "organization": df[pick("Organization")],
        "facility": df[pick("Operation")],
        "property_type": df[pick("Operation Type")],
        "address": df[pick("Address")],
        "postal_code": df[pick("Postal")],
        "ghg_kg": pd.to_numeric(df[pick("GHG")], errors="coerce"),
        "intensity_ewh_per_hdd_sqft": pd.to_numeric(df[pick("HDD")], errors="coerce"),
    })
    return out.assign(year=year)


def fetch_normalized(session: requests.Session | None = None) -> pd.DataFrame:
    """Weather-normalized intensity and GHG per City of Kitchener facility, 2011-2020."""
    session = session or make_session()
    res = next(r for r in resources(session) if r["url"].endswith(NORMALIZED_FILE))
    book = pd.read_excel(io.BytesIO(download(session, res["url"])), sheet_name=None)
    frames = [tidy_normalized_sheet(kitchener_only(df), int(name)) for name, df in book.items()
              if str(name).strip().isdigit() and "Organization" in df.columns]
    return pd.concat(frames, ignore_index=True).sort_values(["year", "facility"]).reset_index(drop=True)
