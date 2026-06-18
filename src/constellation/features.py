"""Window-level feature extraction for anomaly detection.

Telemetry is sliced into per-satellite windows; each window becomes one feature
vector (per-channel mean / std / min / max / first-to-last delta). A window is
labelled anomalous if any sample inside it is anomalous, and split is done at the
*satellite* level so no satellite appears in both train and test.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import WindowConfig
from .schema import CHANNEL_NAMES

_STATS = ("mean", "std", "min", "max", "delta")


def feature_columns() -> list[str]:
    return [f"{ch}__{stat}" for ch in CHANNEL_NAMES for stat in _STATS]


def _window_features(block: np.ndarray) -> np.ndarray:
    """block: (window, n_channels) -> (n_channels * len(_STATS),) feature row."""
    mean = block.mean(axis=0)
    std = block.std(axis=0)
    mn = block.min(axis=0)
    mx = block.max(axis=0)
    delta = block[-1] - block[0]
    # Interleave per channel so columns line up with feature_columns().
    return np.stack([mean, std, mn, mx, delta], axis=1).reshape(-1)


def build_windows(
    df: pd.DataFrame, wcfg: WindowConfig | None = None
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Return (features_df, labels, sat_ids) aligned row-for-row.

    ``features_df`` columns are :func:`feature_columns`; ``labels`` is 0/1 per
    window; ``sat_ids`` identifies the originating satellite of each window.
    """
    wcfg = wcfg or WindowConfig()
    cols = list(CHANNEL_NAMES)
    feats: list[np.ndarray] = []
    labels: list[int] = []
    owners: list[str] = []

    for sat_id, g in df.groupby("sat_id", sort=True):
        g = g.sort_values("ts")
        values = g[cols].to_numpy(dtype=float)
        is_anom = g["is_anomaly"].to_numpy()
        n = len(g)
        for start in range(0, n - wcfg.size + 1, wcfg.stride):
            end = start + wcfg.size
            feats.append(_window_features(values[start:end]))
            labels.append(int(is_anom[start:end].any()))
            owners.append(sat_id)

    features_df = pd.DataFrame(feats, columns=feature_columns())
    return features_df, np.array(labels, dtype=int), np.array(owners)


def train_test_split_by_sat(
    sat_ids: np.ndarray, test_fraction: float = 0.3, seed: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    """Boolean masks splitting windows by satellite (no leakage across split)."""
    rng = np.random.default_rng(seed)
    unique = np.unique(sat_ids)
    rng.shuffle(unique)
    n_test = max(1, int(round(len(unique) * test_fraction)))
    test_sats = set(unique[:n_test].tolist())
    test_mask = np.array([s in test_sats for s in sat_ids])
    return ~test_mask, test_mask
