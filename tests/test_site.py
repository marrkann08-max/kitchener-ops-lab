import json

import numpy as np
import pandas as pd
import pytest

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
    methods = ["Gradient boosting", "Past breaks on the pipe", "Pipe age", "City condition score (today)"]
    paper = pd.DataFrame({"AUC-PR": [0.29, 0.22, 0.17, 0.38], "ROC AUC": [0.91, 0.86, 0.89, 0.95],
                          "× random": [12.0, 8.9, 6.8, 15.6]}, index=methods)
    calls_yearly = pd.DataFrame({"days": [300, 200], "calls": [8e4, 5e4], "handle_s": [120.0, 130.0],
                                 "answer_s": [24.0, 60.0], "service_level": [0.85, 0.75], "abandoned": [0.07, 0.09],
                                 "phone_requests_per_call": [0.68, np.nan]}, index=pd.Index([2019, 2023], name="year"))
    calls_staffing = pd.DataFrame({"calls/day": [320.0, 340.0], "implied agents": [2.6, 2.6], "needed for 80/30": [2.9, 3.2],
                                   "gap": [0.3, 0.6]}, index=pd.Index([2019, 2023], name="year"))
    simulation = pd.DataFrame({"needed_agents": [2.0, 2.4], "gap_corrected": [-0.2, 0.2], "gap_corrected_lo": [-0.3, 0.1],
                               "gap_corrected_hi": [-0.1, 0.3]},
                              index=pd.Index([2019, 2023], name="year"))
    groups = pd.DataFrame({"regional peers": [50], "regional median": [0.8], "Kitchener median": [1.0],
                           "excess GJ/yr": [500.0]}, index=["Offices"])
    ontario = pd.DataFrame({"facility": ["X", "Y"], "group": "Offices", "floor_area_m2": 1000.0, "site_gj": [1300.0, 700.0],
                            "eui": [1.3, 0.7], "regional_median": [0.8, 0.8], "regional_percentile": [0.9, 0.2],
                            "excess_gj": [500.0, 0.0], "check_data": False}, index=pd.Index(["1", "2"], name="pm_property_id"))
    return {"demand_next_day": demand, "calls_next_day": demand * 4, "calls_yearly": calls_yearly,
            "calls_staffing": calls_staffing, "calls_simulation_yearly": simulation,
            "risk_capture_curve": curve, "risk_scores": scores, "risk_segments": segs,
            "risk_paper_split": paper, "energy_benchmark": energy, "energy_by_year": by_year,
            "energy_ontario_groups": groups, "energy_ontario_facilities": ontario}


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
    assert data["calls"]["planner"] == {"year": 2023, "calls_per_day": 340.0, "handle_s": 130.0,
                                        "erlang_over_sim": pytest.approx((2.9 + 3.2) / (2.0 + 2.4))}
    assert data["calls"]["yearly"][1]["sim_gap"] == 0.2 and data["calls"]["yearly"][0]["sim_lo"] == -0.3
    assert data["calls"]["yearly"][1]["needed"] == 3.2 and data["calls"]["yearly"][1]["phone_requests_per_call"] is None
    assert data["risk"]["paper"][0] == {"method": "Gradient boosting", "auc_pr": 0.29, "roc_auc": 0.91, "lift": 12.0}
    assert data["energy"]["ontario_top"][0]["facility"] == "X" and data["energy"]["ontario_share_above"] == 0.5
    assert "NaN" not in text


def test_a_week_missing_a_published_day_is_left_out_of_weekly_error(tmp_path):
    t = tables()
    demand = t["demand_next_day"].copy()
    demand.iloc[3, demand.columns.get_loc("actual")] = np.nan  # 2024-01-04, inside the first whole week
    t["demand_next_day"] = demand
    save_tables(t, tmp_path / "data")
    data = site.demand_data(tmp_path / "data")
    assert [w["week"] for w in data["weekly"]] == ["2024-01-08", "2024-01-15", "2024-01-22"]
    weeks = demand.drop(demand.index[:7]).iloc[:21]
    assert data["weekly_wape"] == abs(weeks["mean"] - weeks["actual"]).sum() / weeks["actual"].sum()


def test_planner_map_uses_the_published_plans_and_customer_bands(tmp_path):
    from kitchener_ops.site import NETWORK_RULES

    pd.DataFrame({"segment": ["a", "b"], "renewable": [True, True], "km": [1.0, 2.0], "rate": [0.5, 0.2],
                  "installed": [1960.0, np.nan], "cost": [1e6, 2e6], "street": ["King St", ""],
                  "customers_band": ["100 to 999", "under 10"]}).to_csv(tmp_path / "renewal_candidates.csv")
    pd.DataFrame({"segment": ["a", "b"], "x0": [0, 5], "y0": [0, 5], "x1": [5, 9], "y1": [5, 9]}).to_csv(
        tmp_path / "network_map_lines.csv", index=False)
    curve = pd.DataFrame([{"budget_m": b, "strategy": r, "chance_over_target": 0.1, "breaks": 1.0,
                           "customer_outages": 10.0, "km_renewed": 1.0} for b in (0.0, 2.0) for r in NETWORK_RULES])
    curve.to_csv(tmp_path / "renewal_budget_curve.csv")
    pd.DataFrame({"strategy": ["risk", "risk", "oldest"], "budget_m": [2.0, 2.0, 2.0], "candidate": [0, 1, 0],
                  "year": [0, 9, 2]}).to_csv(tmp_path / "renewal_plans.csv", index=False)
    m = site.map_data(tmp_path)
    assert m["segments"]["customers"] == ["100 to 999", "under 10"]
    assert m["plans"]["risk"] == [[], [[0, 0]]]  # year 9 is past the map's five years
    assert m["plans"]["oldest"] == [[], [[0, 2]]] and m["plans"]["likelihood"] == [[], []]
