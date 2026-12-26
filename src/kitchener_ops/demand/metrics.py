"""Forecast accuracy measures."""
from __future__ import annotations

import numpy as np
import pandas as pd


def point_scores(y: pd.Series, pred: pd.Series) -> dict:
    y, pred = np.asarray(y, float), np.asarray(pred, float)
    err = pred - y
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        # Weighted absolute percentage error: total miss as a share of total demand.
        "wape": float(np.sum(np.abs(err)) / np.sum(y)) if np.sum(y) else float("nan"),
        "bias": float(np.sum(err) / np.sum(y)) if np.sum(y) else float("nan"),
    }


def pinball(y, q_pred, q: float) -> float:
    y, q_pred = np.asarray(y, float), np.asarray(q_pred, float)
    d = y - q_pred
    return float(np.mean(np.maximum(q * d, (q - 1) * d)))


def interval_scores(y, lower, upper) -> dict:
    y, lower, upper = (np.asarray(a, float) for a in (y, lower, upper))
    return {"coverage": float(np.mean((y >= lower) & (y <= upper))), "mean_width": float(np.mean(upper - lower))}
