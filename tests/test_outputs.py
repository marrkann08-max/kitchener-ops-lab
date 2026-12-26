import pandas as pd
import pytest

from kitchener_ops.outputs import load_table, save_tables


def test_tables_round_trip(tmp_path):
    save_tables({"t": pd.DataFrame({"a": [1.5, 2.0]}, index=pd.Index(["x", "y"], name="k"))}, tmp_path)
    back = load_table("t", tmp_path, index_col="k")
    assert back.loc["y", "a"] == 2.0
    with pytest.raises(FileNotFoundError, match="kops"):
        load_table("missing", tmp_path)
