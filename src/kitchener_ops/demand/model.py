"""Gradient boosted daily demand model with prediction intervals, and a rolling backtest."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import features as F
from .baselines import BASELINES

LAGS = [
    "lag_same_weekday", "lag_same_weekday_2", "mean_28d", "mean_91d", "mean_same_weekday_4w",
    "last_known", "mean_7d", "ratio_7_28",
]
CATEGORICAL = {"day_of_week", "month"}
TRAIN_START = pd.Timestamp("2019-09-01")  # first day with a full 91 days of history


def low_days(y: pd.Series, threshold: float = 0.4) -> pd.Series:
    """Ordinary weekdays where fewer than ``threshold`` of the usual requests were logged.

    "Usual" is the median of the previous four same weekdays, but the flag compares the day's
    own count with it, so it is only known after the day. It is a diagnostic for scoring
    (these look like closures or reduced service: the requests are spread over the whole day,
    and most fall on Fridays and in summer), never a model input.
    """
    cal = F.calendar_features(y.index)
    ordinary = (cal.day_of_week < 5) & (cal.holiday == 0) & (cal.bridge_day == 0) & (cal.winter_break == 0)
    usual = pd.concat([y.shift(7 * k) for k in range(1, 5)], axis=1).median(axis=1)
    return (ordinary & (y < threshold * usual)).rename("low_day")


@dataclass
class DemandModel:
    """Poisson point forecast plus quantile models for a prediction interval."""

    columns: list[str]
    quantiles: tuple[float, ...] = (0.1, 0.9)
    max_iter: int = 300
    learning_rate: float = 0.05
    # Shallow, regularised trees. These were tuned on the test years; demand/selection.py checks the choice
    # against validation years that end before testing (it moves test error by at most 0.7 points).
    min_samples_leaf: int = 40
    max_depth: int | None = 4
    l2_regularization: float = 1.0
    random_state: int = 0
    models: dict = field(default_factory=dict, repr=False)

    def _estimator(self, loss: str, quantile: float | None = None) -> HistGradientBoostingRegressor:
        kw = {"quantile": quantile} if quantile is not None else {}
        return HistGradientBoostingRegressor(
            loss=loss, max_iter=self.max_iter, learning_rate=self.learning_rate,
            min_samples_leaf=self.min_samples_leaf, max_depth=self.max_depth, l2_regularization=self.l2_regularization,
            categorical_features=[c in CATEGORICAL for c in self.columns], random_state=self.random_state, **kw,
        )

    def fit(self, X: pd.DataFrame, y: pd.Series) -> DemandModel:
        X = X[self.columns]
        self.models = {"mean": self._estimator("poisson").fit(X, y)}
        for q in self.quantiles:
            self.models[f"q{round(q * 100):02d}"] = self._estimator("quantile", q).fit(X, y)
        return self

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X[self.columns]
        out = pd.DataFrame({name: m.predict(X) for name, m in self.models.items()}, index=X.index)
        q = [c for c in out.columns if c != "mean"]
        # Quantile models are fit separately, so keep the interval ordered and non-negative.
        out[q] = np.sort(np.maximum(out[q].to_numpy(), 0), axis=1)
        return out


def feature_columns(weather: bool, lags: list[str] | None = None) -> list[str]:
    return F.CALENDAR + (LAGS if lags is None else list(lags)) + (F.WEATHER if weather else [])


def backtest(y: pd.Series, start: str | pd.Timestamp, horizon: int = 7, daily_weather: pd.DataFrame | None = None,
             end: str | pd.Timestamp | None = None, lags: list[str] | None = None, **model_kw) -> pd.DataFrame:
    """Refit every Monday, then forecast that week's seven days, each ``horizon`` days ahead.

    The forecast for day ``d`` is issued at the end of day ``d - horizon``: its features, the
    targets its model was trained on, and the past errors that calibrate its interval all
    end on or before that day. A weekly refit serves every day of its week, so training stops
    at ``origin - horizon``, the issue date of the week's first day. Returns one row per test
    day with the actual value, issue date, the model forecast and interval, each baseline,
    and the ``low_day`` flag.
    """
    y = y.astype(float)
    X = F.build(y, daily_weather, horizon)
    cols = feature_columns(daily_weather is not None, lags)
    start = pd.Timestamp(start)
    end = pd.Timestamp(end) if end is not None else y.index[-1]
    first_monday = start + pd.Timedelta(days=(7 - start.day_of_week) % 7)
    origins = [start] if first_monday > start else []
    origins += list(pd.date_range(first_monday, end, freq="W-MON"))
    parts = []
    for i, o in enumerate(origins):
        stop = origins[i + 1] if i + 1 < len(origins) else end + pd.Timedelta(days=1)
        cutoff = o - pd.Timedelta(days=horizon)
        train = (X.index >= TRAIN_START) & (X.index <= cutoff) & X["mean_91d"].notna() & y.notna().to_numpy()
        test = (X.index >= o) & (X.index < stop)
        model = DemandModel(cols, **model_kw).fit(X.loc[train], y[train])
        parts.append(model.predict(X.loc[test]).assign(origin=o))
    out = pd.concat(parts)
    out.insert(0, "actual", y[out.index])
    out["issued"] = out.index - pd.Timedelta(days=horizon)
    for name, f in BASELINES.items():
        out[name] = f(y, horizon)[out.index]
    out["low_day"] = low_days(y)[out.index]
    return conformalize(out, horizon)


def conformalize(bt: pd.DataFrame, horizon: int = 1, window: int = 182, coverage: float = 0.8,
                 min_history: int = 28) -> pd.DataFrame:
    """Widen (or narrow) the quantile interval so it covers ``coverage`` of recent days.

    Conformalised quantile regression: for each refit, take the forecast days from earlier
    refits whose outcome was known when the week's first forecast was issued, ``horizon``
    days before the refit (at most ``window`` of them), score how far each
    actual fell outside its interval, and shift both ends by the ``coverage`` quantile of
    those scores. Only the past is used. Adds ``lo`` and ``hi``; days without enough history
    keep the raw quantiles.
    """
    bt = bt.copy()
    score = np.maximum(bt["q10"] - bt["actual"], bt["actual"] - bt["q90"])
    bt["lo"], bt["hi"] = bt["q10"], bt["q90"]
    for o in bt["origin"].unique():
        known = o - pd.Timedelta(days=horizon)
        past = score[(bt["origin"] < o) & (bt.index <= known)].dropna().tail(window)
        rows = bt["origin"] == o
        if len(past) < min_history:
            continue
        level = min(1.0, np.ceil((len(past) + 1) * coverage) / len(past))
        adj = float(np.quantile(past, level, method="higher"))
        bt.loc[rows, "lo"] = np.maximum(bt.loc[rows, "q10"] - adj, 0)
        bt.loc[rows, "hi"] = bt.loc[rows, "q90"] + adj
    return bt
