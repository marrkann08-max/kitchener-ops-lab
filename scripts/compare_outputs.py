"""Compare rebuilt result tables with the committed ones, allowing for last-digit noise.

Run after ``kops reproduce``: every CSV under reports/data must keep its rows, columns and order,
text must match exactly and numbers must agree to a relative 1e-4. Exits 1 and lists what moved
otherwise. Reports and the site are rebuilt from these tables, so they are not compared here.

    python scripts/compare_outputs.py [--rtol 1e-4] [--ref HEAD]
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TABLES = Path("reports/data")


def committed(path: Path, ref: str) -> pd.DataFrame | None:
    out = subprocess.run(["git", "show", f"{ref}:{path.as_posix()}"], capture_output=True, text=True, encoding="utf-8")
    return pd.read_csv(io.StringIO(out.stdout)) if out.returncode == 0 else None


def compare(old: pd.DataFrame, new: pd.DataFrame, rtol: float, atol: float) -> list[str]:
    if list(old.columns) != list(new.columns):
        return [f"columns differ: {sorted(set(old.columns) ^ set(new.columns))}"]
    if len(old) != len(new):
        return [f"{len(old)} rows before, {len(new)} now"]
    problems = []
    for col in old.columns:
        a, b = old[col], new[col]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            x, y = a.to_numpy(float), b.to_numpy(float)
            bad = ~(np.isclose(x, y, rtol=rtol, atol=atol) | (np.isnan(x) & np.isnan(y)))
            if bad.any():
                i = int(np.flatnonzero(bad)[0])
                problems.append(f"{col}: {int(bad.sum())} values moved (row {i}: {x[i]!r} -> {y[i]!r})")
        else:
            bad = ~((a.astype(str) == b.astype(str)) | (a.isna() & b.isna()))
            if bad.any():
                i = int(np.flatnonzero(bad.to_numpy())[0])
                problems.append(f"{col}: {int(bad.sum())} values differ (row {i}: {a.iat[i]!r} -> {b.iat[i]!r})")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rtol", type=float, default=1e-4)
    ap.add_argument("--atol", type=float, default=1e-9)
    ap.add_argument("--ref", default="HEAD")
    args = ap.parse_args()
    moved = 0
    files = sorted(TABLES.glob("*.csv"))
    for path in files:
        old = committed(path, args.ref)
        if old is None:
            print(f"new   {path}")
            continue
        problems = compare(old, pd.read_csv(path), args.rtol, args.atol)
        if problems:
            moved += 1
            print(f"MOVED {path}")
            for p in problems:
                print(f"      {p}")
    print(f"{len(files) - moved} of {len(files)} tables match the committed results (rtol {args.rtol:g})")
    return 1 if moved else 0


if __name__ == "__main__":
    sys.exit(main())
