"""Local cache of downloaded sources, with a manifest recording what was fetched and when."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from .sources import SOURCES, Source

DATA_DIR = Path("data")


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


def save(source: Source, df: pd.DataFrame, data_dir: Path = DATA_DIR) -> dict:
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
