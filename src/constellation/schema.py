"""Telemetry schema for the Heliosnet constellation.

A single source of truth for the telemetry channels, the subsystems they belong
to, and the anomaly taxonomy. The streaming producer, the TimescaleDB writer, the
feature builder, and the React console all derive their column lists from here so
the data contract can never drift between components.
"""
from __future__ import annotations

from dataclasses import dataclass

# --- Anomaly taxonomy --------------------------------------------------------

NOMINAL = "nominal"
DRIFT = "drift"
DROPOUT = "dropout"
THERMAL_RUNAWAY = "thermal_runaway"

ANOMALY_TYPES = (DRIFT, DROPOUT, THERMAL_RUNAWAY)


# --- Telemetry channels ------------------------------------------------------


@dataclass(frozen=True)
class Channel:
    name: str
    subsystem: str
    unit: str
    nominal: float  # baseline mean value
    noise: float  # 1-sigma gaussian noise on the baseline


# Ordered list of channels. The numeric channels are the ML feature space.
CHANNELS: tuple[Channel, ...] = (
    # Power
    Channel("bus_voltage_v", "power", "V", 28.0, 0.15),
    Channel("bus_current_a", "power", "A", 6.0, 0.30),
    Channel("battery_soc_pct", "power", "%", 82.0, 1.0),
    Channel("solar_array_w", "power", "W", 240.0, 8.0),
    # Thermal
    Channel("temp_battery_c", "thermal", "degC", 18.0, 0.8),
    Channel("temp_payload_c", "thermal", "degC", 24.0, 1.0),
    Channel("temp_radiator_c", "thermal", "degC", -12.0, 1.5),
    # Attitude / ADCS
    Channel("attitude_error_deg", "adcs", "deg", 0.05, 0.02),
    Channel("gyro_rate_dps", "adcs", "deg/s", 0.0, 0.05),
    # Link
    Channel("snr_db", "link", "dB", 14.0, 0.7),
    Channel("downlink_mbps", "link", "Mbps", 180.0, 12.0),
    Channel("packet_loss_pct", "link", "%", 0.4, 0.2),
    # Payload
    Channel("payload_power_w", "payload", "W", 95.0, 4.0),
    Channel("data_buffer_pct", "payload", "%", 35.0, 5.0),
)

CHANNEL_NAMES: tuple[str, ...] = tuple(c.name for c in CHANNELS)
SUBSYSTEMS: tuple[str, ...] = tuple(dict.fromkeys(c.subsystem for c in CHANNELS))

# Channels each anomaly type perturbs (used by the generator and documented in
# the README so the "real vs simulated" story is explicit).
ANOMALY_CHANNELS: dict[str, tuple[str, ...]] = {
    DRIFT: ("attitude_error_deg", "gyro_rate_dps"),
    DROPOUT: ("snr_db", "downlink_mbps", "packet_loss_pct"),
    THERMAL_RUNAWAY: ("temp_battery_c", "temp_payload_c", "bus_current_a"),
}
