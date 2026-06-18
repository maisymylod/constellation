"""Storage-layer tests.

DDL generation runs without a database. The live round-trip test is skipped
unless a TimescaleDB is reachable (so CI stays infra-free while the test still
guards the real path when `make demo` infra is up).
"""
import psycopg2
import pytest

from constellation import db, metering
from constellation.config import pg_dsn
from constellation.db import ROLLUP_VIEW, ddl_statements
from constellation.schema import CHANNEL_NAMES


def test_ddl_is_generated_from_schema():
    sql = "\n".join(ddl_statements())
    assert "create_hypertable('telemetry'" in sql
    assert "timescaledb.continuous" in sql  # rollup tier
    assert "add_retention_policy" in sql  # hot/cold tiering
    assert "usage_ledger" in sql  # metering surface
    for ch in CHANNEL_NAMES:  # every channel is a column
        assert ch in sql


def _db_available() -> bool:
    try:
        psycopg2.connect(pg_dsn()).close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _db_available(), reason="no TimescaleDB reachable")
def test_live_roundtrip_and_metering():
    db.init_schema()
    metering.seed_default_tenant("test-tenant")
    summary = {t["tenant_id"]: t for t in metering.billing_summary()}
    assert "test-tenant" in summary
    health = db.fleet_health()
    assert "satellites" in health
    # The rollup view exists and is queryable.
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {ROLLUP_VIEW};")
        assert cur.fetchone()[0] >= 0
