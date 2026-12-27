from test_risk_model import synthetic_network

from kitchener_ops.risk import benchmark as BM
from kitchener_ops.risk.model import snapshots


def test_every_model_ranks_the_risky_material_and_the_report_renders():
    pipes, breaks = synthetic_network()
    scores, cal = BM.run(pipes, breaks, test_cutoffs=(2017, 2020))
    assert set(scores["model"]) == set(BM.MODELS) | set(BM.BASELINES.values())
    assert len(scores) == 2 * (len(BM.MODELS) + len(BM.BASELINES))
    learned = scores[scores["model"].isin(BM.MODELS)]
    assert (learned["roc_auc"] > 0.6).all()  # the forest's leaf size is set for the real network, not 600 pipes
    simple = scores[scores["model"].isin(["gradient boosting", "Poisson GLM", "logistic regression"])]
    assert (simple["roc_auc"] > 0.85).all()
    counts = scores[scores["model"].isin(BM.COUNT_MODELS)]
    assert counts["observed_over_expected"].between(0.5, 2).all()
    assert {"CI"} <= set(cal["material"])
    text = BM.build_report(scores, cal)
    assert "## Calibration" in text and "points behind gradient boosting" in text


def test_test_snapshots_are_filled_with_training_medians():
    pipes, breaks = synthetic_network()
    snaps = snapshots(pipes, breaks, ["2014-01-01", "2017-01-01"])
    train, test = snaps[snaps.cutoff.dt.year == 2014], snaps[snaps.cutoff.dt.year == 2017].copy()
    test2 = test.copy()
    test2.loc[test2.index[1:], "age_years"] = 150.0  # change every other test pipe's age
    test2.loc[test2.index[0], "age_years"] = float("nan")
    b = BM.fit_predict("Poisson GLM", train, test2)
    test3 = test.copy()
    test3.loc[test3.index[0], "age_years"] = float("nan")
    c = BM.fit_predict("Poisson GLM", train, test3)
    assert b[0] == c[0]  # the missing value is filled the same way whatever the other test pipes hold
