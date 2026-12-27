"""Break rate model and a temporal backtest that ranks pipes the way a renewal budget is spent."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import average_precision_score, roc_auc_score

from .features import CATEGORICAL, FEATURES, snapshot

FIRST_CUTOFF = 2006
WINDOW_YEARS = 3


def km(df: pd.DataFrame) -> pd.Series:
    return df["length_m"].clip(lower=10) / 1000


@dataclass
class BreakRateModel:
    """Poisson model of breaks per km over the next window, weighted by pipe length."""

    max_iter: int = 300
    learning_rate: float = 0.05
    min_samples_leaf: int = 200
    max_depth: int = 4
    l2_regularization: float = 1.0
    random_state: int = 0
    features: tuple[str, ...] = tuple(FEATURES)

    def fit(self, train: pd.DataFrame) -> BreakRateModel:
        self.model_ = HistGradientBoostingRegressor(
            loss="poisson", max_iter=self.max_iter, learning_rate=self.learning_rate,
            min_samples_leaf=self.min_samples_leaf, max_depth=self.max_depth,
            l2_regularization=self.l2_regularization, categorical_features="from_dtype", random_state=self.random_state,
        ).fit(train[list(self.features)], train["future_breaks"] / km(train), sample_weight=km(train))
        return self

    def rate(self, df: pd.DataFrame) -> np.ndarray:
        """Expected breaks per km over the window."""
        return self.model_.predict(df[list(self.features)])

    def expected_breaks(self, df: pd.DataFrame) -> np.ndarray:
        return self.rate(df) * km(df).to_numpy()


def snapshots(pipes: pd.DataFrame, breaks: pd.DataFrame, cutoffs, window_years: int = WINDOW_YEARS) -> pd.DataFrame:
    """Stack snapshots, with categories shared across all of them."""
    out = pd.concat([snapshot(pipes, breaks, pd.Timestamp(c), window_years) for c in cutoffs], ignore_index=True)
    for c in CATEGORICAL:
        out[c] = out[c].astype(str).astype("category")
    return out


def capture(df: pd.DataFrame, score: str, fractions=(0.01, 0.05, 0.10, 0.20)) -> dict[float, float]:
    """Share of the window's breaks on the riskiest ``fraction`` of network length.

    Pipes are ranked by ``score`` per km, which is how a fixed kilometre budget would pick them.
    """
    d = df.assign(_r=df[score] / km(df)).sort_values("_r", ascending=False, kind="stable")
    cum = d["length_m"].cumsum() / d["length_m"].sum()
    total = d["future_breaks"].sum()
    return {f: float(d.loc[cum <= f, "future_breaks"].sum() / total) if total else float("nan") for f in fractions}


def baseline_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Simple rankings to compare with. Each is "expected breaks" up to a scale."""
    return pd.DataFrame({
        "age": df["age_years"].fillna(0) * km(df),
        "past_breaks": df["breaks_5y"] + 0.1 * df["breaks_all"] + 1e-6 * km(df),
        # Today's condition score (lower is worse). It already reflects breaks inside the test
        # windows, so it is an optimistic comparison, not a fair one.
        "city_condition": (10 - df["condition_score"].fillna(10)) * km(df),
    }, index=df.index)


SCORES = {"model": "Gradient boosting", "past_breaks": "Past breaks on the pipe", "age": "Pipe age",
          "city_condition": "City condition score (today)"}


def backtest(pipes: pd.DataFrame, breaks: pd.DataFrame, test_cutoffs=(2021, 2024), window_years: int = WINDOW_YEARS,
             **model_kw) -> dict[int, pd.DataFrame]:
    """For each test year, train on every earlier snapshot whose window has closed, then score the test snapshot."""
    last = max(test_cutoffs)
    allp = snapshots(pipes, breaks, [f"{y}-01-01" for y in range(FIRST_CUTOFF, last + 1)], window_years)
    years = allp["cutoff"].dt.year
    out = {}
    for t in test_cutoffs:
        train = allp[years <= t - window_years]
        test = allp[years == t].copy()
        test["model"] = BreakRateModel(**model_kw).fit(train).expected_breaks(test)
        out[t] = pd.concat([test, baseline_scores(test)], axis=1)
    return out


def score_table(test: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for col, label in SCORES.items():
        c = capture(test, col)
        rows[label] = {"AUC": roc_auc_score(test["broke"], test[col]),
                       "avg precision": average_precision_score(test["broke"], test[col]),
                       **{f"top {f:.0%} km": v for f, v in c.items()}}
    return pd.DataFrame(rows).T


BLOCK_M = 1000.0  # bootstrap block: pipes in the same 1 km square share soil, pressure and crews


def spatial_blocks(df: pd.DataFrame, block_m: float = BLOCK_M) -> list[np.ndarray]:
    """Row positions of the pipes in each ``block_m`` square; pipes without a location are their own block."""
    if block_m is None or not {"x", "y"} <= set(df.columns):
        return [np.array([i]) for i in range(len(df))]
    gx, gy = np.floor(df["x"].to_numpy() / block_m), np.floor(df["y"].to_numpy() / block_m)
    key = pd.Series([f"{a:.0f}_{b:.0f}" if np.isfinite(a) and np.isfinite(b) else f"pipe_{i}"
                     for i, (a, b) in enumerate(zip(gx, gy))])
    return [np.asarray(v) for v in key.groupby(key).indices.values()]


def _resample(test: pd.DataFrame, blocks: list[np.ndarray], rng) -> pd.DataFrame:
    pick = rng.integers(0, len(blocks), len(blocks))
    return test.iloc[np.concatenate([blocks[i] for i in pick])]


def bootstrap_capture(test: pd.DataFrame, score: str, fraction: float = 0.10, n: int = 500, seed: int = 0,
                      block_m: float | None = BLOCK_M) -> tuple[float, float]:
    """90% bootstrap interval for the capture at ``fraction`` of network length.

    Whole ``block_m`` squares of the network are resampled, not single pipes: breaks cluster in
    space, so treating neighbouring pipes as independent would make the interval too narrow.
    ``block_m=None`` resamples single pipes.
    """
    rng = np.random.default_rng(seed)
    blocks = spatial_blocks(test, block_m)
    vals = [capture(_resample(test, blocks, rng), score, (fraction,))[fraction] for _ in range(n)]
    return float(np.nanpercentile(vals, 5)), float(np.nanpercentile(vals, 95))


def paired_bootstrap(test: pd.DataFrame, a: str, b: str, fraction: float = 0.10, n: int = 500,
                     seed: int = 0, block_m: float | None = BLOCK_M) -> tuple[float, float, float]:
    """Difference in capture between rankings ``a`` and ``b`` on the same resampled squares, with a 90% range."""
    rng = np.random.default_rng(seed)
    blocks = spatial_blocks(test, block_m)
    point = capture(test, a, (fraction,))[fraction] - capture(test, b, (fraction,))[fraction]
    diffs = []
    for _ in range(n):
        s = _resample(test, blocks, rng)
        diffs.append(capture(s, a, (fraction,))[fraction] - capture(s, b, (fraction,))[fraction])
    lo, hi = np.nanpercentile(diffs, [5, 95])
    return float(point), float(lo), float(hi)


def current_scores(pipes: pd.DataFrame, breaks: pd.DataFrame, **model_kw) -> tuple[pd.DataFrame, BreakRateModel]:
    """Today's snapshot with ``expected`` breaks over the next window, from a model trained on every closed window."""
    data_end = breaks["date"].max().normalize()
    closed = range(FIRST_CUTOFF, data_end.year - WINDOW_YEARS + 1)
    train = snapshots(pipes, breaks, [f"{y}-01-01" for y in closed])
    model = BreakRateModel(**model_kw).fit(train)
    now = snapshots(pipes, breaks, [data_end + pd.Timedelta(days=1)])
    for c in ("material", "pressure_zone", "ownership"):
        now[c] = pd.Categorical(now[c].astype(str), categories=train[c].cat.categories)
    now["expected"] = model.expected_breaks(now)
    return now, model
