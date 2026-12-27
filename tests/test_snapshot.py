import json

import pandas as pd
import pytest
from test_store import fake_source

from kitchener_ops.data import snapshot, store
from kitchener_ops.data.sources import SOURCES


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "SOURCES", {"fake": fake_source([])})
    monkeypatch.setitem(SOURCES, "fake", fake_source([]))
    store.fetch(["fake"], data_dir=tmp_path / "data", log=lambda *_: None)
    store.verify(tmp_path / "data", lock=True)
    return tmp_path / "data"


def test_snapshot_round_trip(data_dir, tmp_path):
    path = snapshot.build("v9.9.9", tmp_path / "dist", data_dir)
    assert path.name == "kitchener-ops-data-v9.9.9.zip"

    class Response:
        content = path.read_bytes()

        def raise_for_status(self):
            pass

    fresh = tmp_path / "fresh"
    report = snapshot.fetch("v9.9.9", fresh, log=lambda *_: None, get=lambda url, timeout: Response())
    assert report.set_index("source").at["fake", "status"] == "ok"
    assert store.load("fake", fresh)["a"].tolist() == [1, 2, 3]


def test_snapshot_refuses_changed_data(data_dir, tmp_path):
    pd.DataFrame({"a": [9]}).to_parquet(store.raw_path("fake", data_dir), index=False)
    with pytest.raises(ValueError, match="differs"):
        snapshot.build("v9.9.9", tmp_path / "dist", data_dir)


def test_attribution_names_every_licence(data_dir):
    text = snapshot.attribution(json.loads((data_dir / "manifest.json").read_text()))
    assert "| fake | Fake data | Nobody |" in text and "Open Government Licence" in text
