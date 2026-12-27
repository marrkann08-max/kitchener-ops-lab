from kitchener_ops.risk import benchmark as BM
from tests.test_risk_model import synthetic_network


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
