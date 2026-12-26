import json

import pandas as pd
import pytest

from kitchener_ops.data import store
from kitchener_ops.data.sources import KITCHENER_LICENCE, SOURCES, Source


def fake_source(calls):
    def loader():
        calls.append(1)
        return pd.DataFrame({"a": [1, 2, 3]})
    return Source("fake", "Fake data", "Nobody", "https://example", KITCHENER_LICENCE, loader)


def test_fetch_saves_parquet_and_manifest(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setitem(SOURCES, "fake", fake_source(calls))
    store.fetch(["fake"], data_dir=tmp_path, log=lambda *_: None)
    assert store.load("fake", tmp_path)["a"].tolist() == [1, 2, 3]
    entry = json.loads((tmp_path / "manifest.json").read_text())["fake"]
    assert entry["rows"] == 3 and len(entry["sha256"]) == 64
    assert entry["licence"].startswith("Open Government Licence")


def test_fetch_uses_cache_unless_forced(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setitem(SOURCES, "fake", fake_source(calls))
    for force in (False, False, True):
        store.fetch(["fake"], force=force, data_dir=tmp_path, log=lambda *_: None)
    assert len(calls) == 2


def test_unknown_source(tmp_path):
    with pytest.raises(KeyError, match="unknown source"):
        store.fetch(["nope"], data_dir=tmp_path)


def test_load_before_fetch_explains_what_to_run(tmp_path):
    with pytest.raises(FileNotFoundError, match="kops fetch water_mains"):
        store.load("water_mains", tmp_path)


def test_every_source_names_a_licence():
    for s in SOURCES.values():
        assert s.licence["name"] and s.licence["url"].startswith("https://")
