import numpy as np

from constellation.config import GenConfig
from constellation.generator import generate
from constellation.schema import ANOMALY_TYPES, CHANNEL_NAMES, NOMINAL


def test_shape_and_columns():
    cfg = GenConfig(n_satellites=20, duration_s=60)
    df = generate(cfg)
    assert len(df) == cfg.total_records == 20 * 60
    for ch in CHANNEL_NAMES:
        assert ch in df.columns
    assert {"ts", "sat_id", "anomaly_type", "is_anomaly"} <= set(df.columns)


def test_determinism():
    cfg = GenConfig(n_satellites=15, duration_s=60, seed=123)
    a = generate(cfg)
    b = generate(cfg)
    # Same seed => byte-identical telemetry (reproducible headline numbers).
    assert a.equals(b)


def test_seed_changes_data():
    base = generate(GenConfig(n_satellites=15, duration_s=60, seed=1))
    other = generate(GenConfig(n_satellites=15, duration_s=60, seed=2))
    assert not base["bus_voltage_v"].equals(other["bus_voltage_v"])


def test_anomalies_are_labelled():
    cfg = GenConfig(n_satellites=100, duration_s=120, anomaly_fraction=0.1)
    df = generate(cfg)
    labelled_sats = df.loc[df.is_anomaly == 1, "sat_id"].nunique()
    expected = round(cfg.n_satellites * cfg.anomaly_fraction)
    assert labelled_sats == expected
    assert set(df.anomaly_type.unique()) <= {NOMINAL, *ANOMALY_TYPES}
    # is_anomaly is the indicator for a non-nominal label.
    assert ((df.anomaly_type != NOMINAL) == (df.is_anomaly == 1)).all()


def test_physical_clamps():
    df = generate(GenConfig(n_satellites=30, duration_s=120))
    assert df.battery_soc_pct.between(0, 100).all()
    assert df.packet_loss_pct.between(0, 100).all()
    assert (df.downlink_mbps >= 0).all()


def test_thermal_runaway_raises_temperature():
    df = generate(GenConfig(n_satellites=200, duration_s=300, seed=42))
    runaway = df[df.anomaly_type == "thermal_runaway"]
    nominal = df[df.anomaly_type == NOMINAL]
    assert not runaway.empty
    # Runaway samples are clearly hotter than the nominal population.
    assert runaway.temp_battery_c.mean() > nominal.temp_battery_c.mean() + 5
    assert np.isfinite(runaway.temp_battery_c).all()
