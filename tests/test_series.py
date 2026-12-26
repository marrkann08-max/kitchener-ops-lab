import pandas as pd

from kitchener_ops.demand.series import daily_counts, hourly_counts, local_time


def requests(times, channels=None):
    df = pd.DataFrame({"CREATE_DATE": pd.to_datetime(times, utc=True)})
    if channels is not None:
        df["CHANNEL"] = channels
    return df


def test_local_time_drops_label_without_shifting():
    t = local_time(pd.Series(pd.to_datetime(["2024-07-02 09:15"], utc=True)))
    assert t.dt.tz is None
    assert t.iloc[0] == pd.Timestamp("2024-07-02 09:15")


def test_daily_counts_drops_partial_end_days_and_fills_gaps():
    df = requests(["2024-01-01 15:00", "2024-01-02 09:00", "2024-01-02 10:00", "2024-01-04 11:00", "2024-01-05 08:00"])
    d = daily_counts(df)
    assert list(d.index) == list(pd.date_range("2024-01-02", "2024-01-04"))
    assert d["requests"].tolist() == [2, 0, 1]


def test_daily_counts_by_channel():
    df = requests(
        ["2024-01-01 09:00", "2024-01-02 09:00", "2024-01-02 10:00", "2024-01-03 09:00"],
        ["Voice In", "Voice In", "e-mail In", None],
    )
    d = daily_counts(df, by="CHANNEL")
    assert d.loc["2024-01-02"].to_dict() == {"Unknown": 0, "Voice In": 1, "e-mail In": 1}


def test_hourly_counts_cover_every_hour_of_whole_days():
    df = requests(["2024-01-01 09:00", "2024-01-02 09:10", "2024-01-02 09:50", "2024-01-03 16:00"])
    h = hourly_counts(df)
    assert len(h) == 24
    assert h.loc["2024-01-02 09:00", "requests"] == 2
    assert h["requests"].sum() == 2
