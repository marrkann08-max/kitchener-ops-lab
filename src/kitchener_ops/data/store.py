"""Local cache of downloaded sources, with a manifest recording what was fetched and when."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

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
    """SHA-256 of the table's values, column names and types, independent of the parquet writer.

    The file hash changes whenever pyarrow writes the same table differently; this one changes
    only when the data does.
    """
    h = hashlib.sha256()
    h.update(repr([(str(c), str(t)) for c, t in df.dtypes.items()]).encode())
    h.update(pd.util.hash_pandas_object(df.astype(str), index=False).to_numpy().tobytes())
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
        "content_sha256": content_hash(df),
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


def verify(data_dir: Path = DATA_DIR, reference: dict | None = None, lock: bool = False) -> pd.DataFrame:
    """Check each downloaded table against the reference manifest, never against itself.

    ``ok`` means the table's values match the reference content hash; ``changed`` means the
    source has been refreshed since, so results may differ from the published ones. Downloads
    never write the reference, so a fresh ``kops fetch`` cannot make changed data pass. With
    ``lock``, the local download record replaces the reference: do that only to adopt new data
    on purpose, then rerun everything.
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
        if "content_sha256" in entry:
            status = "ok" if content_hash(df) == entry["content_sha256"] else "changed"
        else:
            status = "ok" if sha256(path) == entry["sha256"] else "changed"
        rows.append({"source": name, "status": status, "rows": len(df), "retrieved_at": entry.get("retrieved_at")})
    return pd.DataFrame(rows)
