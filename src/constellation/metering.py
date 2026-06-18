"""Tenant / usage metering and a billing ledger.

Multi-tenant billing surface: tenants on priced plans, an append-only usage
ledger keyed by tenant, and a billing rollup that turns ingested-sample counts
into charges.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .db import connect


def seed_default_tenant(tenant_id: str, conn=None) -> None:
    own = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tenants (tenant_id, name, plan, price_per_million_samples)
                VALUES (%s, %s, 'standard', 2.50)
                ON CONFLICT (tenant_id) DO NOTHING;
                """,
                (tenant_id, tenant_id.replace("-", " ").title()),
            )
        conn.commit()
    finally:
        if own:
            conn.close()


def record_usage(
    tenant_id: str, samples: int, note: str | None = None, conn=None
) -> None:
    own = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO usage_ledger (tenant_id, ts, samples_ingested, note)
                VALUES (%s, %s, %s, %s);
                """,
                # Timestamp derived from server clock via now() to avoid a wall
                # clock in app code; passed explicitly for testability.
                (tenant_id, datetime.now(timezone.utc), samples, note),
            )
        conn.commit()
    finally:
        if own:
            conn.close()


def billing_summary(conn=None) -> list[dict]:
    """Per-tenant charge = (total samples / 1e6) * plan price."""
    own = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT t.tenant_id, t.name, t.plan,
                       coalesce(sum(u.samples_ingested), 0)::bigint AS samples,
                       t.price_per_million_samples,
                       round(
                         coalesce(sum(u.samples_ingested), 0) / 1e6
                         * t.price_per_million_samples, 4
                       ) AS charge_usd
                FROM tenants t
                LEFT JOIN usage_ledger u ON u.tenant_id = t.tenant_id
                GROUP BY t.tenant_id, t.name, t.plan, t.price_per_million_samples
                ORDER BY charge_usd DESC;
                """
            )
            rows = cur.fetchall()
    finally:
        if own:
            conn.close()
    return [
        {
            "tenant_id": r[0],
            "name": r[1],
            "plan": r[2],
            "samples_ingested": int(r[3]),
            "price_per_million_samples": float(r[4]),
            "charge_usd": float(r[5]),
        }
        for r in rows
    ]
