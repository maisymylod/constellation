"""Stream generated telemetry into Kafka/Redpanda.

Produces one JSON message per (satellite, sample) to the telemetry topic, keyed
by satellite id so a partition holds a satellite's ordered history. Bounded by
:class:`GenConfig` so the demo terminates deterministically.

    python -m constellation.produce
"""
from __future__ import annotations

import json
import sys

from .config import GenConfig, kafka_bootstrap, telemetry_topic
from .generator import generate
from .schema import CHANNEL_NAMES


def _records(cfg: GenConfig):
    df = generate(cfg)
    cols = ["sat_id", *CHANNEL_NAMES, "anomaly_type", "is_anomaly"]
    for row in df[["ts", *cols]].itertuples(index=False):
        rec = {"ts": row.ts.isoformat()}
        for c in cols:
            val = getattr(row, c)
            rec[c] = int(val) if c == "is_anomaly" else val
        yield rec


def main(argv: list[str] | None = None) -> int:
    from kafka import KafkaProducer  # imported lazily so eval/tests need no kafka

    cfg = GenConfig()
    topic = telemetry_topic()
    producer = KafkaProducer(
        bootstrap_servers=kafka_bootstrap(),
        value_serializer=lambda v: json.dumps(v).encode(),
        key_serializer=lambda k: k.encode(),
        linger_ms=20,
        acks=1,
    )
    n = 0
    for rec in _records(cfg):
        producer.send(topic, key=rec["sat_id"], value=rec)
        n += 1
    producer.flush()
    producer.close()
    print(f"produced {n} telemetry records to topic '{topic}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
