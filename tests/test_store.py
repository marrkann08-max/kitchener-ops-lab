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
    assert not (tmp_path / "manifest.json").exists()  # downloads never touch the reference
    entry = json.loads((tmp_path / "raw" / "manifest.json").read_text())["fake"]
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


def test_content_hash_ignores_the_writer_but_not_the_values():
    a = pd.DataFrame({"x": [1, 2], "y": ["p", "q"]})
    assert store.content_hash(a) == store.content_hash(a.copy())
    assert store.content_hash(a) != store.content_hash(a.assign(x=[1, 3]))
    assert store.content_hash(a) != store.content_hash(a.rename(columns={"x": "z"}))


def test_verify_flags_changed_and_missing_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "SOURCES", {"fake": fake_source([])})
    store.fetch(["fake"], data_dir=tmp_path, log=lambda *_: None)
    assert store.verify(tmp_path).set_index("source").at["fake", "status"] == "not in manifest"
    assert store.verify(tmp_path, lock=True).set_index("source").at["fake", "status"] == "ok"
    pd.DataFrame({"a": [1, 2, 4]}).to_parquet(store.raw_path("fake", tmp_path), index=False)
    assert store.verify(tmp_path).set_index("source").at["fake", "status"] == "changed"
    store.raw_path("fake", tmp_path).unlink()
    assert store.verify(tmp_path).set_index("source").at["fake", "status"] == "missing"


def test_refetched_changed_data_cannot_pass_verification(tmp_path, monkeypatch):
    """The reproduce path on a fresh checkout: reference committed, data downloaded anew."""
    monkeypatch.setattr(store, "SOURCES", {"fake": fake_source([])})
    store.fetch(["fake"], data_dir=tmp_path, log=lambda *_: None)
    store.verify(tmp_path, lock=True)  # the published reference
    changed = Source("fake", "Fake data", "Nobody", "https://example", KITCHENER_LICENCE,
                     lambda: pd.DataFrame({"a": [1, 2, 3, 4]}))  # the City has since added a row
    monkeypatch.setattr(store, "SOURCES", {"fake": changed})
    store.fetch(["fake"], force=True, data_dir=tmp_path, log=lambda *_: None)
    assert store.verify(tmp_path).set_index("source").at["fake", "status"] == "changed"


def test_staff_columns_are_never_stored(tmp_path, monkeypatch):
    source = Source("fake", "Fake data", "Nobody", "https://example", KITCHENER_LICENCE,
                    lambda: pd.DataFrame({"a": [1], "CREATE_BY": ["JDOE"], "KU_NOTES": ["added as per J Doe"]}))
    monkeypatch.setitem(SOURCES, "fake", source)
    store.fetch(["fake"], data_dir=tmp_path, log=lambda *_: None)
    assert list(store.load("fake", tmp_path).columns) == ["a"]
