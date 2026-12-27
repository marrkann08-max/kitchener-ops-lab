import pandas as pd

from kitchener_ops.demand import selection as S


def table(used_val=0.30):
    rows = []
    for series in ("requests", "calls"):
        for cfg, val, test in [("original", 0.35, 0.37), ("+ recent lags", 0.33, 0.35), (S.USED, used_val, 0.34)]:
            rows.append({"series": series, "config": cfg, "horizon": 1, "validation_wape": val, "test_wape": test})
    return pd.DataFrame(rows)


def test_section_says_when_validation_agrees():
    text = "\n".join(S.section(table()))
    assert "in all 2 runs" in text and "| requests | 1-day | both (used) | 34.0% | 34.0% |" in text


def test_section_reports_the_cost_when_validation_disagrees():
    text = "\n".join(S.section(table(used_val=0.40)))
    assert "in 0 of 2 runs" in text and "+1.0 to +1.0 points" in text and "less than 1.1 points" in text


def test_backtest_accepts_other_lags():
    from test_model import synthetic

    from kitchener_ops.demand.model import backtest
    y = synthetic(days=900)
    bt = backtest(y, y.index[-30], horizon=1, lags=S.OLD_LAGS, max_iter=20)
    assert len(bt) == 30 and bt["mean"].notna().all()
