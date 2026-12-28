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


def test_canonical_hash_is_the_same_however_pandas_stores_the_columns():
    """Older and newer pandas read the same parquet into different dtypes; the hash must not care."""
    base = pd.DataFrame({
        "name": pd.Series(["a", None, "c"], dtype=object),
        "n": pd.Series([1, 2, 3], dtype="int64"),
        "x": [0.5, float("nan"), 2.0],
        "when": pd.to_datetime(["2024-01-01 05:00", None, "2024-03-01 00:00"]).as_unit("ns").tz_localize("UTC"),
    })
    variants = [
        base.astype({"name": "string"}),
        base.astype({"name": "string[pyarrow]"}),
        base.astype({"n": "Int64"}),
        base.astype({"n": "float64"}),
        base.astype({"x": "Float64"}),
        base.assign(when=base["when"].dt.as_unit("us")),
        base.assign(when=base["when"].dt.as_unit("ms")),
        base.assign(when=base["when"].dt.tz_convert("America/Toronto")),
    ]
    for v in variants:
        assert store.canonical_hash(v) == store.canonical_hash(base), v.dtypes.to_dict()


def test_canonical_hash_still_sees_every_change():
    a = pd.DataFrame({"x": [1, 2], "y": ["p", "q"], "z": [0.1, None]})
    h = store.canonical_hash(a)
    for changed in (a.assign(x=[1, 3]), a.rename(columns={"x": "w"}), a.assign(y=["p", None]),
                    a.assign(z=[0.1, 0.0]), a.iloc[:1], a[["y", "x", "z"]], a.assign(y=["p", "q "])):
        assert store.canonical_hash(changed) != h


def _locked(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "SOURCES", {"fake": fake_source([])})
    store.fetch(["fake"], data_dir=tmp_path, log=lambda *_: None)
    store.verify(tmp_path, lock=True)
    return store.read_reference(tmp_path)


def _status(tmp_path, reference):
    return store.verify(tmp_path, reference=reference).set_index("source").at["fake", "status"]


def test_an_identical_file_passes_even_when_its_content_hash_would_not(tmp_path, monkeypatch):
    """A release snapshot read by another pandas: the bytes are the published ones, so it passes."""
    ref = _locked(tmp_path, monkeypatch)
    ref["fake"] |= {"canonical_sha256": "0" * 64, "content_sha256": "0" * 64}
    assert _status(tmp_path, ref) == "ok"


def test_the_same_values_written_by_another_writer_pass(tmp_path, monkeypatch):
    ref = _locked(tmp_path, monkeypatch)
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(store.raw_path("fake", tmp_path), index=False, compression="gzip")
    assert store.sha256(store.raw_path("fake", tmp_path)) != ref["fake"]["sha256"]
    assert _status(tmp_path, ref) == "ok"


def test_manifests_from_before_the_canonical_hash_still_verify(tmp_path, monkeypatch):
    ref = _locked(tmp_path, monkeypatch)
    df = store.load("fake", tmp_path)
    old = {"fake": {k: v for k, v in ref["fake"].items() if k != "canonical_sha256"} | {"content_sha256": store.content_hash(df)}}
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(store.raw_path("fake", tmp_path), index=False, compression="gzip")
    assert _status(tmp_path, old) == "ok"
    pd.DataFrame({"a": [1, 2, 4]}).to_parquet(store.raw_path("fake", tmp_path), index=False)
    assert _status(tmp_path, old) == "changed"


def test_the_reference_manifest_records_a_canonical_hash_for_every_source():
    from pathlib import Path
    ref = json.loads((Path(__file__).parents[1] / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert set(ref) == set(SOURCES)
    assert all(len(e["canonical_sha256"]) == 64 for e in ref.values())
