import json

import pandas as pd
import pytest
from test_risk_model import synthetic_network

from kitchener_ops.risk import frozen


def _freeze(tmp_path):
    pipes, breaks = synthetic_network()
    known = breaks[breaks["date"] < "2019-01-01"]
    paths = {"path": tmp_path / "restricted" / "frozen.csv", "record": tmp_path / "frozen.json"}
    rec = frozen.freeze(pipes, known, **paths)
    # As if published the day the data ended, so the synthetic breaks after it can be scored.
    rec |= {"frozen_on": rec["breaks_known_through"], "scored_from": rec["window_start"]}
    paths["record"].write_text(json.dumps(rec), encoding="utf-8")
    return breaks, paths, rec


def test_freeze_records_a_checksum_and_a_window_after_the_known_breaks(tmp_path):
    breaks, paths, rec = _freeze(tmp_path)
    assert rec["window_start"] > rec["breaks_known_through"]
    assert pd.Timestamp(rec["window_end"]) - pd.Timestamp(rec["window_start"]) > pd.Timedelta(days=3 * 365 - 2)
    assert json.loads(paths["record"].read_text())["forecast_sha256"] == rec["forecast_sha256"]
    fc = pd.read_csv(paths["path"])
    assert set(frozen.RANKINGS) <= set(fc.columns) and fc["gbm_expected"].gt(0).all()
    with pytest.raises(FileExistsError):
        frozen.freeze(*synthetic_network(), **paths)


def test_scoring_uses_only_breaks_after_the_freeze_and_finds_the_risky_material(tmp_path):
    breaks, paths, rec = _freeze(tmp_path)
    scores, status = frozen.score(breaks, **paths)
    after = breaks[(breaks["date"] >= rec["window_start"]) & (breaks["date"] <= rec["window_end"])]
    assert status["breaks_since"] == len(after) > 0
    s = scores.set_index("ranking")["capture_10pct"]
    assert s["Gradient boosting (break model)"] > s["Pipe age"] - 0.2 and s["Readable GLM"] > 0.2
    text = frozen.report(rec, scores, status)
    assert rec["forecast_sha256"] in text and "| Readable GLM |" in text


def test_an_edited_forecast_cannot_be_scored(tmp_path):
    breaks, paths, _ = _freeze(tmp_path)
    fc = pd.read_csv(paths["path"])
    fc.loc[0, "gbm_expected"] *= 10
    fc.to_csv(paths["path"], index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="does not match the checksum"):
        frozen.score(breaks, **paths)


def test_breaks_before_the_forecast_was_published_do_not_count(tmp_path):
    breaks, paths, rec = _freeze(tmp_path)
    late = pd.Timestamp(rec["window_start"]) + pd.Timedelta(days=200)
    rec |= {"frozen_on": (late - pd.Timedelta(days=1)).date().isoformat(), "scored_from": None}
    paths["record"].write_text(json.dumps(rec), encoding="utf-8")
    _, status = frozen.score(breaks, **paths)
    counted = breaks[(breaks["date"] >= late) & (breaks["date"] <= rec["window_end"])]
    assert status["scored_from"] == late.date().isoformat() and status["breaks_since"] == len(counted)
    assert frozen.scored_from("2026-12-27", "2026-12-09") == pd.Timestamp("2026-12-28")
    assert frozen.scored_from("2026-12-01", "2026-12-09") == pd.Timestamp("2026-12-09")
