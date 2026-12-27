import numpy as np
import pandas as pd
import pytest

from kitchener_ops.risk.model import backtest, bootstrap_capture, capture, score_table


def test_capture_ranks_per_km():
    df = pd.DataFrame({
        "length_m": [1000.0, 100.0, 900.0], "future_breaks": [2, 1, 0],
        "s": [3.0, 1.0, 0.1],  # per km: 3, 10, 0.11
    })
    c = capture(df, "s", (0.05, 0.6))
    assert c[0.05] == pytest.approx(1 / 3)  # only the short pipe fits in 5% of 2 km
    assert c[0.6] == pytest.approx(1.0)


def synthetic_network(n=600, seed=0):
    rng = np.random.default_rng(seed)
    material = rng.choice(["CI", "PVC"], n, p=[0.3, 0.7])
    installed = pd.to_datetime(np.where(material == "CI", "1955-01-01", "1995-01-01"))
    pipes = pd.DataFrame({
        "pipe_id": np.arange(n), "material": material, "diameter_mm": 150, "length_m": rng.uniform(50, 400, n),
        "installed": installed, "lined": 0, "pressure_zone": "Z", "ownership": "KITCHENER",
        "condition_score": np.where(material == "CI", 4.0, 9.0), "x": rng.uniform(0, 5000, n), "y": rng.uniform(0, 5000, n),
    })
    rows = []
    for _, p in pipes.iterrows():
        rate = (0.25 if p.material == "CI" else 0.01) * p.length_m / 100  # breaks per year
        k = rng.poisson(rate * 20)
        for d in pd.Timestamp("2004-01-01") + pd.to_timedelta(rng.uniform(0, 20 * 365, k), unit="D"):
            rows.append({"date": d, "pipe_id": p.pipe_id, "x": p.x, "y": p.y})
    breaks = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    breaks["pipe_id"] = breaks["pipe_id"].astype("Int64")
    return pipes, breaks


def test_backtest_finds_the_risky_material():
    pipes, breaks = synthetic_network()
    out = backtest(pipes, breaks, test_cutoffs=(2020,), max_iter=50, min_samples_leaf=20)
    test = out[2020]
    assert {"model", "age", "past_breaks", "city_condition"} <= set(test.columns)
    assert test.loc[test.material == "CI", "model"].mean() > 5 * test.loc[test.material == "PVC", "model"].mean()
    table = score_table(test)
    assert table.loc["Gradient boosting", "AUC"] > 0.75
    lo, hi = bootstrap_capture(test, "model", n=50)
    assert 0 <= lo <= hi <= 1


def test_spatial_bootstrap_is_wider_when_errors_cluster():
    from kitchener_ops.risk.model import paired_bootstrap, spatial_blocks

    rng = np.random.default_rng(3)
    n = 3000
    x, y = rng.uniform(0, 10_000, n), rng.uniform(0, 10_000, n)
    square = (np.floor(x / 1000) * 10 + np.floor(y / 1000)).astype(int)
    risk = rng.normal(size=n)
    # Each ranking misjudges whole squares at a time, as a model missing a local factor would.
    err_a, err_b = rng.normal(0, 1.5, 100)[square], rng.normal(0, 1.5, 100)[square]
    test = pd.DataFrame({"x": x, "y": y, "length_m": 100.0, "future_breaks": rng.poisson(0.2 * np.exp(risk)),
                         "a": np.exp(risk + err_a), "b": np.exp(risk + err_b)})
    assert len(spatial_blocks(test)) == 100
    _, lo_p, hi_p = paired_bootstrap(test, "a", "b", n=300, block_m=None)
    _, lo_s, hi_s = paired_bootstrap(test, "a", "b", n=300)
    assert hi_s - lo_s > 1.1 * (hi_p - lo_p)
