"""Committed tables may say how large failures are, but never pin an exact one to a place or an asset."""
from pathlib import Path

import pandas as pd
import pytest

from kitchener_ops.risk.network_report import customer_band

TABLES = sorted((Path(__file__).resolve().parents[1] / "reports" / "data").glob("*.csv"))
CONSEQUENCE = {"customers_out", "customers_per_break", "customers_if_stuck", "extra_customers", "hydrants_out",
               "own_customers"}
LOCATION = {"street", "pipe_id", "segment", "valve_id", "segment_a", "segment_b", "x0", "y0", "WATVALVEID"}


@pytest.mark.parametrize("path", TABLES, ids=lambda p: p.name)
def test_no_public_table_ties_an_exact_consequence_to_a_location(path):
    cols = set(pd.read_csv(path, nrows=0).columns)
    found = (sorted(cols & CONSEQUENCE), sorted(cols & LOCATION))
    assert not (found[0] and found[1]), f"{path.name}: {found[0]} with {found[1]}"


def test_customer_bands_cover_every_count():
    bands = customer_band(pd.Series([0.0, 9.4, 9.6, 99.0, 150.0, 999.4, 4500.0]))
    assert bands.tolist() == ["under 10", "under 10", "10 to 99", "10 to 99", "100 to 999", "100 to 999", "1,000 or more"]
