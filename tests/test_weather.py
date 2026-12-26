import pandas as pd

from kitchener_ops.data.weather import stitch_daily


def frame(dates, temp):
    return pd.DataFrame({"LOCAL_DATE": pd.to_datetime(dates), "MEAN_TEMPERATURE": temp})


def test_stitch_prefers_newest_station_on_overlap():
    old = frame(["2010-01-01", "2010-01-02"], [1.0, 2.0])
    new = frame(["2010-01-02", "2010-01-03"], [20.0, 30.0])
    out = stitch_daily({"old": old, "new": new})
    assert out["LOCAL_DATE"].dt.day.tolist() == [1, 2, 3]
    assert out["MEAN_TEMPERATURE"].tolist() == [1.0, 20.0, 30.0]
    assert out["CLIMATE_IDENTIFIER"].tolist() == ["old", "new", "new"]
