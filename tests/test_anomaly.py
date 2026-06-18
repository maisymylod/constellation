import numpy as np

from constellation.anomaly import (
    IsolationForestDetector,
    forecast_residual_flags,
    score_to_metrics,
)
from constellation.eval import run


def test_score_to_metrics_math():
    y_true = np.array([1, 1, 0, 0, 1])
    y_pred = np.array([1, 0, 0, 1, 1])
    r = score_to_metrics(y_true, y_pred)
    assert (r.tp, r.fp, r.tn, r.fn) == (2, 1, 1, 1)
    assert r.precision == 2 / 3
    assert r.recall == 2 / 3
    assert abs(r.f1 - 2 / 3) < 1e-9


def test_forecast_residual_flags_a_spike():
    rng = np.random.default_rng(0)
    series = rng.normal(10.0, 0.1, size=200)
    series[120] += 8.0  # injected spike
    flags = forecast_residual_flags(series, z_thresh=4.0)
    flagged = np.flatnonzero(flags)
    # The spike itself is flagged; the EWMA forecast takes a few steps to
    # re-converge, so detections cluster at/just after it. A handful of isolated
    # false positives on pure noise are expected and acceptable — the cluster
    # around the true event must dominate.
    assert flags[120] == 1
    in_cluster = np.sum((flagged >= 120) & (flagged <= 130))
    out_cluster = len(flagged) - in_cluster
    assert in_cluster >= 5
    assert in_cluster > out_cluster


def test_detector_separates_anomalies():
    rng = np.random.default_rng(0)
    normal = rng.normal(0, 1, size=(200, 6))
    anom = rng.normal(6, 1, size=(20, 6))
    det = IsolationForestDetector().fit(normal)
    # Anomalous rows score higher than normal rows on average.
    assert det.anomaly_score(anom).mean() > det.anomaly_score(normal).mean()


# --- Quality gate ------------------------------------------------------------
# These thresholds are the CI regression gate: a model/data change that drops
# detection below them fails the build. Values sit safely under the measured
# operating point (precision~0.65, recall~0.81, F1~0.72).

RECALL_FLOOR = 0.70
F1_FLOOR = 0.60


def test_quality_gate_detection_performance():
    metrics = run()["metrics"]
    assert metrics["recall"] >= RECALL_FLOOR, metrics
    assert metrics["f1"] >= F1_FLOOR, metrics
