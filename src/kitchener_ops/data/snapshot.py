"""Versioned data snapshots: the exact input tables a release's results were built from.

City sources are live and change, so ``kops fetch`` today may not return what the published
reports used. Each GitHub release carries a zip of ``data/raw`` and ``data/manifest.json``,
with the attribution each source's licence asks for. ``kops fetch --snapshot <tag>``
downloads it and checks every table against the manifest.
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import requests

from . import store

REPO = "marrkann08-max/kitchener-ops-lab"


def asset_name(tag: str) -> str:
    return f"kitchener-ops-data-{tag}.zip"


def asset_url(tag: str) -> str:
    return f"https://github.com/{REPO}/releases/download/{tag}/{asset_name(tag)}"


def attribution(manifest: dict) -> str:
    """One line per source, with its publisher, licence and retrieval time."""
    lines = [
        "# Data in this snapshot",
        "",
        "Tables downloaded by `kops fetch` and used for the published results of Kitchener Operations Lab. "
        "They are republished unchanged apart from conversion to parquet, under each source's licence. "
        "This is an independent project, not affiliated with or endorsed by any of the publishers.",
        "",
        "| table | title | publisher | licence | retrieved | rows |",
        "|---|---|---|---|---|---:|",
    ]
    for name, e in sorted(manifest.items()):
        lines.append(f"| {name} | {e['title']} | {e['publisher']} | [{e['licence']}]({e['licence_url']}) | "
                     f"{e['retrieved_at'][:10]} | {e['rows']:,} |")
    licences = sorted({(e["licence"], e["licence_url"]) for e in manifest.values()})
    lines += ["", "Attribution:", ""]
    for name, url in licences:
        if "Environment and Climate Change Canada" in name:
            lines.append(f"- Data provided by Environment and Climate Change Canada, under its [data licence]({url}).")
        else:
            lines.append(f"- Contains information licensed under the [{name}]({url}).")
    return "\n".join(lines) + "\n"


def build(tag: str, out_dir: Path = Path("dist"), data_dir: Path = store.DATA_DIR) -> Path:
    """Zip the manifest, every table it lists and the attribution; refuse if any table differs."""
    report = store.verify(data_dir)
    bad = report[report["status"] != "ok"]
    if len(bad):
        raise ValueError(f"data differs from the manifest: {', '.join(bad['source'])}")
    manifest = store.read_reference(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / asset_name(tag)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(store.manifest_path(data_dir), "manifest.json")
        z.writestr("ATTRIBUTION.md", attribution(manifest))
        for name in sorted(manifest):
            z.write(store.raw_path(name, data_dir), f"raw/{name}.parquet")
    return path


def fetch(tag: str, data_dir: Path = store.DATA_DIR, log=print, get=requests.get):
    """Download a release's snapshot into ``data_dir`` and check it against its manifest."""
    log(f"downloading {asset_url(tag)}")
    r = get(asset_url(tag), timeout=120)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        names = set(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
        missing = [n for n in manifest if f"raw/{n}.parquet" not in names]
        if missing:
            raise ValueError(f"snapshot {tag} lacks {', '.join(missing)}")
        (data_dir / "raw").mkdir(parents=True, exist_ok=True)
        for n in manifest:
            store.raw_path(n, data_dir).write_bytes(z.read(f"raw/{n}.parquet"))
        store.local_manifest_path(data_dir).write_bytes(z.read("manifest.json"))
    # Checked against the snapshot's own manifest: an older release may differ from today's reference.
    report = store.verify(data_dir, reference=manifest)
    log(report.to_string(index=False))
    return report
