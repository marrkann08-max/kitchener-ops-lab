import pandas as pd
import pytest

from kitchener_ops.data.energy import YEARLY_FILE, kitchener_only, municipal_only, rename_yearly, tidy_normalized_sheet


def yearly_raw():
    return pd.DataFrame({
        "Year": [2025, 2025],
        "Organization": ["City of Kitchener", "City of Waterloo"],
        "Property Name": ["ACTIVA SPORTSPLEX", "RIM PARK"],
        "Primary Property Type - Self Selected": ["Ice/Curling Rink", "Indoor Arena"],
        "Portfolio Manager Property ID": [1, 2],
        "Address": ["135 LENNOX LEWIS", "x"],
        "Postal Code": ["N2C 0A3", "x"],
        "Property GFA - Self-Reported (m\u00b2)": [10283, 1],
        "Number of Buildings": [1, 1],
        "Electricity Use - Grid Purchase (kWh)": [1_000_000, 1],
        "Natural Gas Use (GJ)": [5000, 1],
        "Site Energy Use (GJ)": [8600, 1],
        "Source Energy Use (GJ)": [12000, 1],
    })


def test_keeps_only_kitchener_and_renames():
    out = rename_yearly(kitchener_only(yearly_raw()))
    assert len(out) == 1
    row = out.iloc[0]
    assert row["facility"] == "ACTIVA SPORTSPLEX"
    assert row["floor_area_m2"] == 10283
    assert row["electricity_kwh"] == 1_000_000


def test_organization_match_ignores_case_and_spaces():
    df = pd.DataFrame({"Organization": [" CITY OF KITCHENER ", "Kitchener Utilities"]})
    assert len(kitchener_only(df)) == 1


def test_missing_column_is_reported():
    with pytest.raises(KeyError, match="Natural Gas"):
        rename_yearly(yearly_raw().drop(columns="Natural Gas Use (GJ)"))


def test_normalized_sheet_handles_both_header_styles():
    for ghg, hdd in [("2015 GHG Emissions (kg)", "2015 Energy Intensity (eWh/HDD/sq. ft)"),
                     ("GHG Emissions (kg)", "Energy Intensity (eWh/HDD/sq. ft)")]:
        df = pd.DataFrame({"Organization": ["City of Kitchener"], "Operation": ["CITY HALL"],
                           "Operation Type": ["Administrative offices"], "Address": ["200 KING"],
                           "Postal Code": ["N2G 4G7"], ghg: [1000], hdd: [5.5], "Energy Intensity (ekWh/ML)": [None]})
        out = tidy_normalized_sheet(df, 2015)
        assert out.iloc[0][["ghg_kg", "intensity_ewh_per_hdd_sqft", "year"]].tolist() == [1000, 5.5, 2015]


@pytest.mark.parametrize("name, year", [("2025_final_data_set.xlsx", "2025"), ("2021_final_bps_dataset.xlsx", "2021")])
def test_yearly_file_pattern(name, year):
    assert YEARLY_FILE.match(name).group(1) == year


def test_yearly_pattern_skips_french_and_older_files():
    assert not YEARLY_FILE.match("les_donnees_de_2025_relatives.xlsx")
    assert not YEARLY_FILE.match("2019_final_data_set.xlsx")
    assert not YEARLY_FILE.match("2020_final_data_set_1.xlsx")
    assert not YEARLY_FILE.match("2021_final_bps_dataset_french.xlsx")


def test_optional_columns_are_kept_or_filled():
    raw = yearly_raw().assign(Sector=["Municipal", "School Boards"], City=["Kitchener", "Waterloo"])
    raw["Weather Normalized Site Energy Use (GJ)"] = [8400, "Not Available"]
    out = rename_yearly(raw)
    assert list(out["sector"]) == ["Municipal", "School Boards"] and out["site_energy_wn_gj"].iloc[0] == 8400
    assert rename_yearly(yearly_raw())["city"].isna().all()


def test_municipal_only():
    df = pd.DataFrame({"Sector": ["Municipal", " municipal", "Public Hospital"]})
    assert len(municipal_only(df)) == 2
