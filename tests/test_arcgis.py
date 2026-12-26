import pandas as pd
import pytest

from kitchener_ops.data.arcgis import fetch_layer, layer_url


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class FakeSession:
    """Serves a fake layer of `n` rows, `page` rows per request."""

    def __init__(self, n=5, page=2, drop_last_page=False):
        self.n, self.page, self.drop_last_page = n, page, drop_last_page
        self.calls = []

    def get(self, url, params, timeout):
        self.calls.append(params)
        if params == {"f": "json"}:
            return FakeResponse({
                "objectIdField": "OBJECTID",
                "maxRecordCount": self.page,
                "fields": [{"name": "OBJECTID", "type": "esriFieldTypeOID"},
                           {"name": "WHEN", "type": "esriFieldTypeDate"}],
            })
        if params.get("returnCountOnly") == "true":
            return FakeResponse({"count": self.n})
        start = params["resultOffset"]
        stop = min(start + params["resultRecordCount"], self.n)
        if self.drop_last_page and stop == self.n:
            return FakeResponse({"features": []})
        feats = [{"attributes": {"OBJECTID": i + 1, "WHEN": 86_400_000 * i},
                  "geometry": {"x": -80.5, "y": 43.4}} for i in range(start, stop)]
        return FakeResponse({"features": feats})


def test_reads_every_page_in_order():
    s = FakeSession(n=5, page=2)
    df = fetch_layer("https://example/FeatureServer", session=s)
    assert df["OBJECTID"].tolist() == [1, 2, 3, 4, 5]
    offsets = [c["resultOffset"] for c in s.calls if "resultOffset" in c]
    assert offsets == [0, 2, 4]
    assert all(c["orderByFields"] == "OBJECTID ASC" for c in s.calls if "resultOffset" in c)


def test_dates_become_utc_timestamps():
    df = fetch_layer("https://example/FeatureServer", session=FakeSession(n=2))
    assert df["WHEN"].iloc[1] == pd.Timestamp("1970-01-02", tz="UTC")


def test_geometry_is_kept_as_json():
    df = fetch_layer("https://example/FeatureServer", session=FakeSession(n=1), geometry=True)
    assert df["geometry"].iloc[0] == '{"x": -80.5, "y": 43.4}'


def test_missing_rows_are_an_error():
    with pytest.raises(RuntimeError, match="expected 5 rows"):
        fetch_layer("https://example/FeatureServer", session=FakeSession(n=5, page=2, drop_last_page=True))


@pytest.mark.parametrize("url, expected", [
    ("https://x/FeatureServer", "https://x/FeatureServer/0"),
    ("https://x/FeatureServer/", "https://x/FeatureServer/0"),
    ("https://x/FeatureServer/3", "https://x/FeatureServer/3"),
])
def test_layer_url(url, expected):
    assert layer_url(url) == expected
