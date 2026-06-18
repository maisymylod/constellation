import numpy as np

from constellation.config import GenConfig, WindowConfig
from constellation.features import (
    build_windows,
    feature_columns,
    train_test_split_by_sat,
)
from constellation.generator import generate
from constellation.schema import CHANNEL_NAMES


def test_feature_columns_length():
    # mean/std/min/max/delta per channel.
    assert len(feature_columns()) == len(CHANNEL_NAMES) * 5


def test_window_counts_and_alignment():
    cfg = GenConfig(n_satellites=10, duration_s=60)
    df = generate(cfg)
    X, y, sats = build_windows(df, WindowConfig(size=30, stride=30))
    windows_per_sat = cfg.samples_per_sat // 30
    assert len(X) == len(y) == len(sats) == 10 * windows_per_sat
    assert list(X.columns) == feature_columns()
    assert set(np.unique(y)) <= {0, 1}


def test_split_has_no_satellite_leakage():
    cfg = GenConfig(n_satellites=40, duration_s=60)
    df = generate(cfg)
    _, _, sats = build_windows(df)
    train_mask, test_mask = train_test_split_by_sat(sats, test_fraction=0.3, seed=1)
    assert train_mask.sum() > 0 and test_mask.sum() > 0
    assert not (train_mask & test_mask).any()
    train_sats = set(sats[train_mask])
    test_sats = set(sats[test_mask])
    assert train_sats.isdisjoint(test_sats)
