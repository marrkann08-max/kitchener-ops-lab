"""Tables saved next to the reports, for the results site and anyone re-using them."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

TABLE_DIR = Path("reports/data")


def save_tables(tables: dict[str, pd.DataFrame], folder: Path = TABLE_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(folder / f"{name}.csv", float_format="%.6g")


def load_table(name: str, folder: Path = TABLE_DIR, **kw) -> pd.DataFrame:
    path = folder / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: run the kops command that writes it")
    return pd.read_csv(path, **kw)
