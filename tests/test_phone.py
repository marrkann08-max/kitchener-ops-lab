import pandas as pd
import pytest

from kitchener_ops.data.phone import parse

# Records run together with no newline between them, as in the published file.
SAMPLE = ('"PHONE_DATE","PHONE_QUEUE","PHONE_METRIC","PHONE_VALUE"\n'
          '"06-MAR-19","MainCSQ","Calls Presented",282"06-MAR-19","MainCSQ","Avg Handle Time",94'
          '"06-MAR-19","MainCSQ","Calls Abandoned",19"07-MAR-19","MainCSQ","Calls Presented",275'
          '"07-MAR-19","MainCSQ","Avg Handle Time",108.5"07-MAR-19","MainCSQ","Calls Abandoned",17')


def test_parse_reads_records_without_newlines():
    df = parse(SAMPLE)
    assert list(df["date"]) == [pd.Timestamp("2019-03-06"), pd.Timestamp("2019-03-07")]
    assert df["calls_presented"].tolist() == [282, 275]
    assert df["avg_handle_s"].tolist() == [94, 108.5]
    assert set(df.columns) >= {"queue", "calls_abandoned"}


def test_identical_duplicates_collapse_and_conflicting_days_are_dropped():
    same = parse(SAMPLE + '"07-MAR-19","MainCSQ","Calls Presented",275')
    assert same["calls_presented"].tolist() == [282, 275]
    clash = parse(SAMPLE + '"07-MAR-19","MainCSQ","Calls Presented",1')
    assert clash["date"].tolist() == [pd.Timestamp("2019-03-06")]
    assert clash.attrs["dropped_conflicting_days"] == 1


def test_parse_rejects_empty_files():
    with pytest.raises(ValueError, match="no phone"):
        parse("nothing here")
