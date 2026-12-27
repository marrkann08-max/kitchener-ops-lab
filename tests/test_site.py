import json

import numpy as np
import pandas as pd

from kitchener_ops import site
from kitchener_ops.outputs import save_tables


def tables():
    days = pd.date_range("2024-01-01", periods=30, name="date")
    rng = np.random.default_rng(0)
    actual = rng.poisson(80, len(days)).astype(float)
    demand = pd.DataFrame({"actual": actual, "mean": actual + 5, "q10": actual - 20, "q90": actual + 20,
                           "lo": actual - 25, "hi": actual + 25, "seasonal_naive": actual + 10,
                           "same_weekday_mean": actual - 8, "low_day": False}, index=days)
    share = pd.Index([i / 100 for i in range(101)], name="network_share")
    curve = pd.DataFrame({k: np.sqrt(share) if k == "model" else share for k in site.RISK_METHODS}, index=share)
    scores = pd.DataFrame({"top 10% km": [0.5, 0.45, 0.25, 0.53]},
                          index=["Gradient boosting", "Past breaks on the pipe", "Pipe age", "City condition score (today)"])
    segs = pd.DataFrame({"street": ["King St", np.nan], "pipes": [2, 1], "length_m": [100.0, 80.0], "material": ["CI", "DI"],
                         "oldest": [1950, 1970], "breaks_all": [3, 1], "breaks_5y": [1, 0], "expected": [0.4, 0.1],
                         "per_km": [4.0, 1.25], "condition": [4.0, np.nan]}, index=pd.Index(["R1", "R2"], name="segment"))
    energy = pd.DataFrame({"facility": ["A", "B", "C"], "group": "Pools", "floor_area_m2": 1000.0,
                           "site_norm_gj": [2000.0, 3000.0, 1000.0], "eui": [2.0, 3.0, 1.0], "peer_median_eui": 2.0,
                           "ratio_to_peers": [1.0, 1.5, 0.5], "excess_gj": [0.0, 1000.0, 0.0], "trend_per_year": 0.01,
                           "ranked": True, "check_data": [False, False, True]}, index=pd.Index([1, 2, 3], name="pm_property_id"))
    by_year = pd.DataFrame({"year": [2022, 2023], "reported": [10.0, 11.0], "normalized": [10.5, 10.6],
                            "facilities": [3, 3], "hdd": [4100.0, 3700.0]})
    return {"demand_next_day": demand, "risk_capture_curve": curve, "risk_scores": scores, "risk_segments": segs,
            "energy_benchmark": energy, "energy_by_year": by_year}


def test_site_data_is_valid_json_and_summarises_each_stage(tmp_path):
    save_tables(tables(), tmp_path / "data")
    path = site.write(tmp_path / "docs", tmp_path / "data")
    text = path.read_text(encoding="utf-8")
    data = json.loads(text.split("window.KOPS_DATA = ", 1)[1].rstrip().rstrip(";"))
    assert len(data["demand"]["weekly"]) == 4  # whole weeks only
    assert {m["method"] for m in data["demand"]["methods"]} == set(site.DEMAND_METHODS.values())
    assert data["risk"]["top10"]["Gradient boosting"] == 0.5
    assert data["risk"]["segments"][1]["street"] == "" and data["risk"]["segments"][1]["condition"] is None
    assert [f["facility"] for f in data["energy"]["top"]] == ["B", "A"]  # C is flagged as data to check
    assert data["energy"]["excess_share"] == 1000 / 5000
    assert "NaN" not in text
