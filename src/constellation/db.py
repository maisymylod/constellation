"""TimescaleDB schema and queries for the telemetry data plane.

All DDL is generated from :mod:`constellation.schema` so the storage layer can
never drift from the telemetry contract. Demonstrates the petabyte *pattern* at
demo scale: a hypertable (time partitioning), a continuous aggregate (rollups /
downsampling), and a retention policy (hot/cold tiering).

CLI:
    python -m constellation.db --init        # create schema in $PG_DSN
    python -m constellation.db --print-ddl   # print canonical DDL to stdout
"""
from __future__ import annotations

import sys

import psycopg2

from .config import pg_dsn
from .schema import CHANNEL_NAMES, SUBSYSTEMS

ROLLUP_VIEW = "telemetry_rollup_30s"


def _telemetry_columns_ddl() -> str:
    cols = ",\n    ".join(f"{name} double precision" for name in CHANNEL_NAMES)
    return cols


def _rollup_select_ddl() -> str:
    aggs = []
    for name in CHANNEL_NAMES:
        aggs.append(f"avg({name}) AS {name}_avg")
    # Keep peak values for the channels operators watch most closely.
    aggs.append("max(temp_battery_c) AS temp_battery_c_max")
    aggs.append("min(snr_db) AS snr_db_min")
    return ",\n    ".join(aggs)


def ddl_statements() -> list[str]:
    """Canonical, idempotent DDL for the data plane."""
    return [
        "CREATE EXTENSION IF NOT EXISTS timescaledb;",
        f"""CREATE TABLE IF NOT EXISTS telemetry (
    ts timestamptz NOT NULL,
    sat_id text NOT NULL,
    {_telemetry_columns_ddl()},
    anomaly_type text,
    is_anomaly smallint
);""",
        # 1-minute chunks: time partitioning, the core hypertable primitive.
        "SELECT create_hypertable('telemetry', 'ts', "
        "chunk_time_interval => INTERVAL '1 minute', if_not_exists => TRUE);",
        "CREATE INDEX IF NOT EXISTS idx_telemetry_sat_ts "
        "ON telemetry (sat_id, ts DESC);",
        # Continuous aggregate: 30s rollups per satellite (downsampling tier).
        f"""CREATE MATERIALIZED VIEW IF NOT EXISTS {ROLLUP_VIEW}
WITH (timescaledb.continuous) AS
SELECT time_bucket('30 seconds', ts) AS bucket,
    sat_id,
    {_rollup_select_ddl()},
    sum(is_anomaly) AS anomaly_samples,
    count(*) AS sample_count
FROM telemetry
GROUP BY bucket, sat_id
WITH NO DATA;""",
        # Retention: drop raw telemetry after 7 days (hot/cold tiering pattern).
        "SELECT add_retention_policy('telemetry', INTERVAL '7 days', "
        "if_not_exists => TRUE);",
        # Tenant / usage-metering surface for multi-tenant billing.
        """CREATE TABLE IF NOT EXISTS tenants (
    tenant_id text PRIMARY KEY,
    name text NOT NULL,
    plan text NOT NULL DEFAULT 'standard',
    price_per_million_samples numeric NOT NULL DEFAULT 2.50
);""",
        """CREATE TABLE IF NOT EXISTS usage_ledger (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    ts timestamptz NOT NULL,
    samples_ingested bigint NOT NULL,
    note text
);""",
        "CREATE INDEX IF NOT EXISTS idx_usage_tenant_ts "
        "ON usage_ledger (tenant_id, ts DESC);",
    ]


def connect(dsn: str | None = None):
    return psycopg2.connect(dsn or pg_dsn())


def init_schema(dsn: str | None = None) -> None:
    with connect(dsn) as conn, conn.cursor() as cur:
        for stmt in ddl_statements():
            cur.execute(stmt)
        conn.commit()


def refresh_rollup(dsn: str | None = None) -> None:
    """Materialise the continuous aggregate (manual refresh for the demo).

    ``refresh_continuous_aggregate`` cannot run inside a transaction block, so we
    drive a dedicated autocommit connection and avoid psycopg2's connection
    context manager (which would open a transaction around the CALL).
    """
    conn = connect(dsn)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(
                f"CALL refresh_continuous_aggregate('{ROLLUP_VIEW}', NULL, NULL);"
            )
    finally:
        conn.close()


# --- Query / analytics layer -------------------------------------------------


def fleet_health(dsn: str | None = None) -> dict:
    """Point-in-time fleet aggregate from the most recent sample per satellite."""
    with connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (sat_id) sat_id, ts, is_anomaly,
                       battery_soc_pct, temp_battery_c, snr_db
                FROM telemetry ORDER BY sat_id, ts DESC
            )
            SELECT count(*) AS sats,
                   coalesce(sum(is_anomaly), 0) AS anomalous,
                   round(avg(battery_soc_pct)::numeric, 2) AS avg_soc,
                   round(avg(temp_battery_c)::numeric, 2) AS avg_batt_temp,
                   round(avg(snr_db)::numeric, 2) AS avg_snr
            FROM latest;
            """
        )
        row = cur.fetchone()
    return {
        "satellites": row[0],
        "anomalous_now": int(row[1]),
        "avg_battery_soc_pct": float(row[2]) if row[2] is not None else None,
        "avg_battery_temp_c": float(row[3]) if row[3] is not None else None,
        "avg_snr_db": float(row[4]) if row[4] is not None else None,
        "subsystems": list(SUBSYSTEMS),
    }


def satellite_series(
    sat_id: str, channel: str, limit: int = 600, dsn: str | None = None
) -> list[dict]:
    """Historical range query for one satellite / channel (per-sat drilldown)."""
    if channel not in CHANNEL_NAMES:
        raise ValueError(f"unknown channel: {channel}")
    with connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT ts, {channel}, is_anomaly
            FROM telemetry WHERE sat_id = %s
            ORDER BY ts DESC LIMIT %s;
            """,
            (sat_id, limit),
        )
        rows = cur.fetchall()
    return [
        {"ts": r[0].isoformat(), "value": r[1], "is_anomaly": int(r[2] or 0)}
        for r in reversed(rows)
    ]


def top_anomalous(limit: int = 10, dsn: str | None = None) -> list[dict]:
    """Satellites with the most anomalous samples (uses the rollup tier)."""
    with connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT sat_id, sum(anomaly_samples)::bigint AS anomalous,
                   sum(sample_count)::bigint AS total
            FROM {ROLLUP_VIEW}
            GROUP BY sat_id HAVING sum(anomaly_samples) > 0
            ORDER BY anomalous DESC LIMIT %s;
            """,
            (limit,),
        )
        rows = cur.fetchall()
    return [
        {"sat_id": r[0], "anomalous_samples": int(r[1]), "total_samples": int(r[2])}
        for r in rows
    ]


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if "--print-ddl" in argv:
        print("\n\n".join(ddl_statements()))
        return 0
    if "--init" in argv:
        init_schema()
        print(f"schema initialised in {pg_dsn()}")
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
