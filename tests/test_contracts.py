import pandas as pd

from kitchener_ops.data import contracts
from kitchener_ops.data.sources import SOURCES


def test_every_source_has_a_contract():
    assert set(contracts.CONTRACTS) == set(SOURCES)


def good_buildings(n=150):
    return pd.DataFrame({"BUILDINGID": range(n)})


def test_a_good_table_passes():
    assert contracts.check("buildings_city_owned", good_buildings()) == []


def test_contract_catches_renames_types_duplicates_ranges_and_short_downloads():
    assert contracts.check("buildings_city_owned", good_buildings().rename(columns={"BUILDINGID": "ID"})) == [
        "BUILDINGID: missing"]
    assert "expected number" in contracts.check("buildings_city_owned", good_buildings().astype(str))[0]
    dup = pd.concat([good_buildings(), good_buildings().head(3)])
    assert contracts.check("buildings_city_owned", dup) == ["BUILDINGID: 3 duplicate values"]
    assert "expected at least" in contracts.check("buildings_city_owned", good_buildings(10))[0]
    places = pd.DataFrame({"city": [f"c{i}" for i in range(600)], "lat": 43.4, "lon": -80.5})
    assert contracts.check("ontario_places", places) == []
    places.loc[0, "lat"] = 4340  # a unit or scaling change
    assert contracts.check("ontario_places", places) == ["lat: maximum 4,340 above 57"]
