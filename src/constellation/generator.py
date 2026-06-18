"""Deterministic telemetry generator for the Heliosnet constellation.

Produces a vectorised, fully-labelled time-series dataset: every satellite emits
one record per sample across all channels in :mod:`constellation.schema`, with a
diurnal component on the power/thermal channels, per-satellite offsets, and
injectable anomalies that carry ground-truth labels for the ML stage.

The *inputs* (telemetry) are simulated — this is stated plainly in the README.
The *outputs* (anomaly detection metrics) are computed by running real models on
this data, never hand-written.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import GenConfig
from .schema import (
    ANOMALY_CHANNELS,
    CHANNEL_NAMES,
    CHANNELS,
    DRIFT,
    DROPOUT,
    NOMINAL,
    THERMAL_RUNAWAY,
)

# Orbital period used for the diurnal-style oscillation on solar/thermal channels.
_ORBIT_PERIOD_S = 5400.0  # ~90 min LEO orbit


def _baseline(cfg: GenConfig, rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Nominal telemetry for every (sat, sample) before anomalies are injected.

    Returns a dict of channel -> array shaped (n_satellites, samples_per_sat).
    """
    n, m = cfg.n_satellites, cfg.samples_per_sat
    t = np.arange(m) / cfg.sample_hz  # seconds
    phase = rng.uniform(0, 2 * np.pi, size=(n, 1))  # per-sat orbital phase
    orbit = np.sin(2 * np.pi * t[None, :] / _ORBIT_PERIOD_S + phase)  # (n, m)

    out: dict[str, np.ndarray] = {}
    for ch in CHANNELS:
        # Per-sat constant offset so satellites are not identical, then noise.
        offset = rng.normal(0.0, ch.noise, size=(n, 1))
        noise = rng.normal(0.0, ch.noise, size=(n, m))
        signal = np.full((n, m), ch.nominal, dtype=float) + offset + noise
        # Solar/thermal channels track the orbit (sunlit vs eclipse).
        if ch.name == "solar_array_w":
            signal += 60.0 * np.clip(orbit, 0, None)
        elif ch.name in ("temp_battery_c", "temp_radiator_c", "temp_payload_c"):
            signal += 3.0 * orbit
        elif ch.name == "battery_soc_pct":
            signal += 4.0 * orbit
        out[ch.name] = signal
    # Physical clamps.
    out["battery_soc_pct"] = np.clip(out["battery_soc_pct"], 0, 100)
    out["packet_loss_pct"] = np.clip(out["packet_loss_pct"], 0, 100)
    out["data_buffer_pct"] = np.clip(out["data_buffer_pct"], 0, 100)
    return out


def _inject_anomalies(
    cfg: GenConfig,
    channels: dict[str, np.ndarray],
    rng: np.random.Generator,
) -> np.ndarray:
    """Mutate ``channels`` in place; return a (n, m) object array of labels."""
    n, m = cfg.n_satellites, cfg.samples_per_sat
    labels = np.full((n, m), NOMINAL, dtype=object)

    n_anom = int(round(cfg.n_satellites * cfg.anomaly_fraction))
    anom_sats = rng.choice(n, size=n_anom, replace=False)
    types = rng.choice([DRIFT, DROPOUT, THERMAL_RUNAWAY], size=n_anom)

    for sat, atype in zip(anom_sats, types):
        # Anomaly occupies a contiguous tail-ish window of the timeline.
        start = int(rng.integers(low=m // 4, high=max(m // 4 + 1, m - m // 5)))
        end = m
        dur = end - start
        ramp = np.linspace(0.0, 1.0, dur)  # severity grows over the window
        labels[sat, start:end] = atype

        if atype == DRIFT:
            # Slow linear drift away from the attitude setpoint.
            channels["attitude_error_deg"][sat, start:end] += ramp * 1.2
            channels["gyro_rate_dps"][sat, start:end] += ramp * 0.4
        elif atype == DROPOUT:
            # Comms link collapses: SNR and throughput fall, loss spikes.
            channels["snr_db"][sat, start:end] -= ramp * 11.0
            channels["downlink_mbps"][sat, start:end] *= 1.0 - ramp * 0.92
            channels["packet_loss_pct"][sat, start:end] += ramp * 55.0
        elif atype == THERMAL_RUNAWAY:
            # Exponential temperature climb with rising current draw.
            channels["temp_battery_c"][sat, start:end] += np.expm1(ramp * 2.2) * 6.0
            channels["temp_payload_c"][sat, start:end] += np.expm1(ramp * 1.6) * 4.0
            channels["bus_current_a"][sat, start:end] += ramp * 3.0

    channels["packet_loss_pct"] = np.clip(channels["packet_loss_pct"], 0, 100)
    channels["downlink_mbps"] = np.clip(channels["downlink_mbps"], 0, None)
    return labels


def generate(cfg: GenConfig | None = None) -> pd.DataFrame:
    """Generate a labelled telemetry dataset.

    Columns: ``ts`` (UTC), ``sat_id``, one column per channel, ``anomaly_type``
    (str), and ``is_anomaly`` (0/1). Deterministic for a fixed ``cfg.seed``.
    """
    cfg = cfg or GenConfig()
    rng = np.random.default_rng(cfg.seed)

    channels = _baseline(cfg, rng)
    labels = _inject_anomalies(cfg, channels, rng)

    n, m = cfg.n_satellites, cfg.samples_per_sat
    sat_ids = np.array([f"HEL-{i:04d}" for i in range(n)])
    # Epoch-based timestamps (fixed origin => deterministic, no wall clock).
    base = np.datetime64("2026-01-01T00:00:00")
    step = np.timedelta64(int(1000 / cfg.sample_hz), "ms")
    ts = base + np.arange(m) * step  # (m,)

    frame = {
        "ts": np.repeat(ts[None, :], n, axis=0).reshape(-1),
        "sat_id": np.repeat(sat_ids[:, None], m, axis=1).reshape(-1),
    }
    for name in CHANNEL_NAMES:
        frame[name] = channels[name].reshape(-1)
    flat_labels = labels.reshape(-1)
    frame["anomaly_type"] = flat_labels
    frame["is_anomaly"] = (flat_labels != NOMINAL).astype("int8")

    df = pd.DataFrame(frame)
    return df.sort_values(["ts", "sat_id"], ignore_index=True)


__all__ = ["generate", "ANOMALY_CHANNELS"]
