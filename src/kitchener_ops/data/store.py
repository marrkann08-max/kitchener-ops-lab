"""Local cache of downloaded sources, with a manifest recording what was fetched and when."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .sources import SOURCES, Source

DATA_DIR = Path("data")
# Columns some City layers carry that name or identify staff (editor usernames, free-text notes such as
# "added as per <name>"). Nothing here uses them, so they are dropped before anything is stored or shared.
STAFF_COLUMNS = ("CREATE_BY", "UPDATE_BY", "KU_NOTES", "ENGINEERING_NOTES")


def raw_path(name: str, data_dir: Path = DATA_DIR) -> Path:
    return data_dir / "raw" / f"{name}.parquet"


def manifest_path(data_dir: Path = DATA_DIR) -> Path:
    """The reference manifest: the data the published results were built from (committed)."""
    return data_dir / "manifest.json"


def local_manifest_path(data_dir: Path = DATA_DIR) -> Path:
    """What was downloaded on this machine (not committed). ``fetch`` writes only this one."""
    return data_dir / "raw" / "manifest.json"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_manifest(data_dir: Path = DATA_DIR) -> dict:
    """The local download record, falling back to the reference where nothing was recorded."""
    return _read(manifest_path(data_dir)) | _read(local_manifest_path(data_dir))


def read_reference(data_dir: Path = DATA_DIR) -> dict:
    return _read(manifest_path(data_dir))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_hash(df: pd.DataFrame) -> str:
    """The first content hash, kept so manifests written with it still verify.

    It hashes pandas' own type names and string forms, so it depends on the pandas version that
    read the file: :func:`canonical_hash` replaces it.
    """
    h = hashlib.sha256()
    h.update(repr([(str(c), str(t)) for c, t in df.dtypes.items()]).encode())
    h.update(pd.util.hash_pandas_object(df.astype(str), index=False).to_numpy().tobytes())
    return h.hexdigest()


_NULL = "\x00"


def _canonical_values(s: pd.Series) -> list[str]:
    """Each value as plain text that does not depend on how pandas stores the column.

    Missing values (None, NaN, NaT, pd.NA) are one token; booleans are true/false; whole numbers
    are written as integers whether the column is int64, Int64 or float; other numbers use
    Python's shortest round-trip form; timestamps are integer nanoseconds, in UTC when they
    carry a time zone, whatever their unit; everything else is its text.
    """
    null = s.isna().to_numpy()
    if pd.api.types.is_bool_dtype(s.dtype):
        vals = ["true" if v else "false" for v in s.to_numpy(dtype=object, na_value=False).tolist()]
    elif pd.api.types.is_datetime64_any_dtype(s.dtype):
        if getattr(s.dtype, "tz", None) is not None:
            s = s.dt.tz_convert("UTC").dt.tz_localize(None)
        vals = [str(v) for v in s.to_numpy(dtype="datetime64[ns]").view("int64").tolist()]
    elif pd.api.types.is_integer_dtype(s.dtype):
        vals = [str(v) for v in s.to_numpy(dtype="int64", na_value=0).tolist()]
    elif pd.api.types.is_numeric_dtype(s.dtype):
        vals = [str(int(v)) if v.is_integer() else repr(v)
                for v in s.to_numpy(dtype="float64", na_value=np.nan).tolist()]
    else:
        vals = [str(v) for v in s.tolist()]
    return [_NULL if n else v for v, n in zip(vals, null, strict=True)]


def canonical_hash(df: pd.DataFrame) -> str:
    """SHA-256 of the table's column names and values, the same under every supported pandas.

    The file hash changes whenever pyarrow writes the same table differently, and pandas' type
    names change between versions (object, str, string); this hash changes only when a column
    name or a value does.
    """
    h = hashlib.sha256()
    h.update(json.dumps([str(c) for c in df.columns]).encode())
    h.update(f"\x1d{len(df)}".encode())
    for col in df.columns:
        h.update(b"\x1d")
        h.update("\x1e".join(_canonical_values(df[col])).encode("utf-8", "surrogatepass"))
    return h.hexdigest()


def drop_staff_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop(columns=[c for c in STAFF_COLUMNS if c in df.columns])


def save(source: Source, df: pd.DataFrame, data_dir: Path = DATA_DIR) -> dict:
    df = drop_staff_columns(df)
    path = raw_path(source.name, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    entry = {
        "title": source.title,
        "publisher": source.publisher,
        "url": source.url,
        "licence": source.licence["name"],
        "licence_url": source.licence["url"],
        "retrieved_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "rows": len(df),
        "columns": len(df.columns),
        "sha256": sha256(path),
        "canonical_sha256": canonical_hash(df),
    }
    local = _read(local_manifest_path(data_dir))
    local[source.name] = entry
    _write(local_manifest_path(data_dir), local)
    return entry


def load(name: str, data_dir: Path = DATA_DIR) -> pd.DataFrame:
    path = raw_path(name, data_dir)
    if not path.exists():
        raise FileNotFoundError(f"{name} has not been downloaded yet; run: kops fetch {name}")
    return pd.read_parquet(path)


def fetch(names: list[str] | None = None, force: bool = False, data_dir: Path = DATA_DIR, log=print) -> None:
    for name in names or list(SOURCES):
        if name not in SOURCES:
            raise KeyError(f"unknown source {name!r}; choose from {', '.join(SOURCES)}")
        if raw_path(name, data_dir).exists() and not force:
            log(f"{name}: cached ({read_manifest(data_dir).get(name, {}).get('rows', '?')} rows); use --force to refresh")
            continue
        log(f"{name}: downloading from {SOURCES[name].publisher}...")
        entry = save(SOURCES[name], SOURCES[name].loader(), data_dir)
        log(f"{name}: {entry['rows']:,} rows")


def _matches(entry: dict, path: Path, df: pd.DataFrame) -> bool:
    """Exact bytes first; then the version-independent hash; then the first content hash."""
    if entry.get("sha256") == sha256(path):
        return True
    if "canonical_sha256" in entry:
        return canonical_hash(df) == entry["canonical_sha256"]
    return "content_sha256" in entry and content_hash(df) == entry["content_sha256"]


def verify(data_dir: Path = DATA_DIR, reference: dict | None = None, lock: bool = False) -> pd.DataFrame:
    """Check each downloaded table against the reference manifest, never against itself.

    ``ok`` means the file is byte-for-byte the one recorded, or, if it was written by another
    pyarrow, that its column names and values match the recorded canonical hash. ``changed``
    means the source has been refreshed since, so results may differ from the published ones.
    Downloads never write the reference, so a fresh ``kops fetch`` cannot make changed data pass.
    With ``lock``, the local download record replaces the reference: do that only to adopt new
    data on purpose, then rerun everything.
    """
    if lock:
        local = _read(local_manifest_path(data_dir))
        if not local:
            raise FileNotFoundError("no local download record to lock; run kops fetch first")
        _write(manifest_path(data_dir), read_reference(data_dir) | local)
    reference = read_reference(data_dir) if reference is None else reference
    rows = []
    for name in sorted(set(reference) | set(SOURCES)):
        entry, path = reference.get(name), raw_path(name, data_dir)
        if entry is None or not path.exists():
            rows.append({"source": name, "status": "missing" if entry else "not in manifest", "rows": None})
            continue
        df = pd.read_parquet(path)
        status = "ok" if _matches(entry, path, df) else "changed"
        rows.append({"source": name, "status": status, "rows": len(df), "retrieved_at": entry.get("retrieved_at")})
    return pd.DataFrame(rows)
