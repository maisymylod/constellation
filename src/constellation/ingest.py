"""Kafka/Redpanda -> TimescaleDB ingestion with batched writes and metering.

Consumes telemetry messages, batch-inserts them into the hypertable, records
per-tenant usage in the billing ledger, and refreshes the continuous-aggregate
rollup. Stops after an idle timeout so the demo run is bounded.

    python -m constellation.ingest [--expect N]
"""
from __future__ import annotations

import json
import sys

import psycopg2.extras

from .config import kafka_bootstrap, pg_dsn, telemetry_topic
from .db import connect, init_schema, refresh_rollup
from .metering import record_usage, seed_default_tenant
from .schema import CHANNEL_NAMES

_INSERT_COLS = ["ts", "sat_id", *CHANNEL_NAMES, "anomaly_type", "is_anomaly"]
_DEFAULT_TENANT = "heliosnet-ops"


def _row(rec: dict) -> tuple:
    return tuple(rec.get(c) for c in _INSERT_COLS)


def _flush(conn, batch: list[tuple]) -> int:
    if not batch:
        return 0
    cols = ", ".join(_INSERT_COLS)
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            f"INSERT INTO telemetry ({cols}) VALUES %s",
            batch,
            page_size=1000,
        )
    conn.commit()
    return len(batch)


def main(argv: list[str] | None = None) -> int:
    from kafka import KafkaConsumer  # lazy import

    argv = argv if argv is not None else sys.argv[1:]
    expect = None
    if "--expect" in argv:
        expect = int(argv[argv.index("--expect") + 1])

    init_schema()
    seed_default_tenant(_DEFAULT_TENANT)

    consumer = KafkaConsumer(
        telemetry_topic(),
        bootstrap_servers=kafka_bootstrap(),
        value_deserializer=lambda v: json.loads(v.decode()),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
        group_id="constellation-ingest",
        consumer_timeout_ms=8000,  # stop when the stream goes idle
    )

    written = 0
    batch: list[tuple] = []
    with connect(pg_dsn()) as conn:
        for msg in consumer:
            batch.append(_row(msg.value))
            if len(batch) >= 2000:
                written += _flush(conn, batch)
                record_usage(_DEFAULT_TENANT, len(batch), conn=conn)
                batch = []
            if expect and written >= expect:
                break
        if batch:
            written += _flush(conn, batch)
            record_usage(_DEFAULT_TENANT, len(batch), conn=conn)
    consumer.close()

    refresh_rollup()
    print(f"ingested {written} records; rollup refreshed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
