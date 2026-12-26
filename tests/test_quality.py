import pandas as pd

from kitchener_ops.data.quality import check_breaks, check_energy, missing_days


def test_missing_days_finds_the_gap():
    s = pd.Series(pd.to_datetime(["2024-01-01 12:00", "2024-01-02 12:00", "2024-01-06 12:00"], utc=True))
    n, runs = missing_days(s)
    assert n == 3
    assert runs == ["2024-01-03 to 2024-01-05 (3 days)"]


def test_break_linking_counts_only_main_breaks():
    breaks = pd.DataFrame({
        "INCIDENT_DATE": pd.to_datetime(["2020-01-01", "2021-01-01", "2022-01-01"], utc=True),
        "BREAK_TYPE": ["MAIN", "MAIN", "SERVICE"],
        "BREAK_APPARENT_CAUSE": ["AGE", "FROST", "OTHER"],
        "ASSET_YEAR_INSTALLED": [1960, None, 1990],
        "ASSETID": [1, 99, 2],
    })
    mains = pd.DataFrame({"WATMAINID": [1, 2]})
    text = " ".join(check_breaks(breaks, mains))
    assert "1 of 2 (50.0%)" in text


def test_energy_flags_missing_values():
    df = pd.DataFrame({"year": [2024, 2025], "facility": ["A", "A"], "site_energy_gj": [100.0, 0.0],
                       "floor_area_m2": [50.0, None], "property_type": ["Rink", "Rink"]})
    text = " ".join(check_energy(df))
    assert "no site energy: 1" in text and "no floor area: 1" in text
    assert "Facilities present in every year: 1" in text


def test_mains_report_placeholder_scores():
    from kitchener_ops.data.quality import check_mains

    df = pd.DataFrame({"STATUS": ["ACTIVE"] * 3, "MATERIAL": ["CI", "PVC", "DI"],
                       "INSTALLATION_DATE": pd.to_datetime(["1950-01-01", "1990-01-01", "2000-01-01"], utc=True),
                       "CONDITION_SCORE": [-1.0, 5.0, 9.0], "CRITICALITY": [-1, 0, 6]})
    text = " ".join(check_mains(df))
    assert "-1 (a placeholder for not scored): 1 (33.3%)" in text
    assert "real scores run 5.0 to 9.0" in text
    assert "Criticality of -1 or 0 (not rated): 2" in text
