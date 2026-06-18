"""Configuration for telemetry generation and the anomaly pipeline.

Everything that affects generated data is captured here and seeded, so that
`make demo` produces byte-identical telemetry and identical evaluation metrics on
any machine. The README's headline numbers are reproducible because of this.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class GenConfig:
    """Parameters for a deterministic telemetry run."""

    n_satellites: int = 300
    duration_s: int = 600  # seconds of telemetry per satellite
    sample_hz: float = 1.0  # samples per second per satellite
    seed: int = 42
    anomaly_fraction: float = 0.08  # fraction of satellites carrying an anomaly

    @property
    def samples_per_sat(self) -> int:
        return int(self.duration_s * self.sample_hz)

    @property
    def total_records(self) -> int:
        return self.n_satellites * self.samples_per_sat


@dataclass(frozen=True)
class WindowConfig:
    """Windowing for feature extraction."""

    size: int = 30  # samples per window
    stride: int = 30  # non-overlapping by default


@dataclass(frozen=True)
class DetectorConfig:
    """IsolationForest anomaly detector."""

    n_estimators: int = 200
    # Expected anomalous-window fraction. ~8% of satellites carry an anomaly but
    # only the tail of their timeline is affected, so the window-level rate is
    # ~4.5%. Matching contamination to that rate is what makes precision usable.
    contamination: float = 0.05
    seed: int = 7


# Full-fleet profile referenced in docs (~2,400 sats). Kept small by default so
# `make demo` runs in well under five minutes on a laptop.
FLEET_CONFIG = GenConfig(n_satellites=2400, duration_s=600)


def kafka_bootstrap() -> str:
    return os.environ.get("KAFKA_BOOTSTRAP", "localhost:19092")


def telemetry_topic() -> str:
    return os.environ.get("TELEMETRY_TOPIC", "heliosnet.telemetry")


def pg_dsn() -> str:
    return os.environ.get(
        "PG_DSN",
        # Host port 5544 (mapped to the container's 5432) avoids clashing with a
        # Postgres a developer may already run on the standard port.
        "postgresql://heliosnet:heliosnet@localhost:5544/heliosnet",
    )
