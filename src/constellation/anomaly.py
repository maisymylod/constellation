"""Anomaly detection over telemetry windows.

Primary detector is an unsupervised IsolationForest on standardised window
features — it never sees the ground-truth labels during training; labels are used
only to *measure* it. A simple forecast-residual baseline is included for
comparison and explainability.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from .config import DetectorConfig


@dataclass
class EvalResult:
    precision: float
    recall: float
    f1: float
    tp: int
    fp: int
    tn: int
    fn: int
    n: int

    def as_dict(self) -> dict:
        return {
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "confusion_matrix": {
                "tp": self.tp,
                "fp": self.fp,
                "tn": self.tn,
                "fn": self.fn,
            },
            "n_windows": self.n,
        }


def score_to_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> EvalResult:
    y_true = y_true.astype(bool)
    y_pred = y_pred.astype(bool)
    tp = int(np.sum(y_true & y_pred))
    fp = int(np.sum(~y_true & y_pred))
    tn = int(np.sum(~y_true & ~y_pred))
    fn = int(np.sum(y_true & ~y_pred))
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    return EvalResult(precision, recall, f1, tp, fp, tn, fn, len(y_true))


class IsolationForestDetector:
    """Unsupervised window-level anomaly detector."""

    def __init__(self, cfg: DetectorConfig | None = None) -> None:
        self.cfg = cfg or DetectorConfig()
        self.scaler = StandardScaler()
        self.model = IsolationForest(
            n_estimators=self.cfg.n_estimators,
            contamination=self.cfg.contamination,
            random_state=self.cfg.seed,
            n_jobs=-1,
        )

    def fit(self, X: np.ndarray) -> "IsolationForestDetector":
        Xs = self.scaler.fit_transform(X)
        self.model.fit(Xs)
        return self

    def anomaly_score(self, X: np.ndarray) -> np.ndarray:
        """Higher = more anomalous."""
        Xs = self.scaler.transform(X)
        return -self.model.score_samples(Xs)

    def predict(self, X: np.ndarray) -> np.ndarray:
        """1 = anomaly, 0 = nominal (per IsolationForest's own threshold)."""
        Xs = self.scaler.transform(X)
        return (self.model.predict(Xs) == -1).astype(int)


def forecast_residual_flags(
    series: np.ndarray, alpha: float = 0.3, z_thresh: float = 4.0
) -> np.ndarray:
    """EWMA forecast-residual detector for a single channel time-series.

    Flags samples whose residual against a one-step EWMA forecast exceeds
    ``z_thresh`` robust sigma. Used as an explainable baseline and in tests.
    """
    series = np.asarray(series, dtype=float)
    forecast = np.empty_like(series)
    forecast[0] = series[0]
    for i in range(1, len(series)):
        forecast[i] = alpha * series[i - 1] + (1 - alpha) * forecast[i - 1]
    resid = np.abs(series - forecast)
    mad = np.median(np.abs(resid - np.median(resid))) or 1e-9
    z = resid / (1.4826 * mad)
    return (z > z_thresh).astype(int)
