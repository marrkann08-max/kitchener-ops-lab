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
    return data_dir / "manifest.json"


def read_manifest(data_dir: Path = DATA_DIR) -> dict:
    p = manifest_path(data_dir)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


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
    manifest = read_manifest(data_dir)
    manifest[source.name] = entry
    manifest_path(data_dir).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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


def verify(data_dir: Path = DATA_DIR, record: bool = False) -> pd.DataFrame:
    """Check each downloaded table against the manifest the published reports were built from.

    ``ok`` means the values match the recorded content hash; ``changed`` means the source has
    been refreshed since, so results may differ from the published ones. With ``record``, a
    missing content hash is filled in from the file on disk (for manifests written before it
    was recorded) and the table counts as ``recorded``.
    """
    manifest = read_manifest(data_dir)
    rows = []
    for name in sorted(set(manifest) | set(SOURCES)):
        entry, path = manifest.get(name), raw_path(name, data_dir)
        if entry is None or not path.exists():
            rows.append({"source": name, "status": "missing" if entry else "not in manifest", "rows": None})
            continue
        df = pd.read_parquet(path)
        h = content_hash(df)
        if "content_sha256" not in entry and record and sha256(path) == entry["sha256"]:
            entry["content_sha256"] = h
            status = "recorded"
        elif "content_sha256" in entry:
            status = "ok" if h == entry["content_sha256"] else "changed"
        else:
            status = "ok" if sha256(path) == entry["sha256"] else "changed"
        rows.append({"source": name, "status": status, "rows": len(df), "retrieved_at": entry.get("retrieved_at")})
    if record:
        manifest_path(data_dir).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return pd.DataFrame(rows)
