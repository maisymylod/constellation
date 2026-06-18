"""API routing tests using FastAPI's TestClient with the DB layer stubbed.

No database required: db/metering calls are monkeypatched so the HTTP contract
(routes, validation, shapes) is exercised in plain CI.
"""
from fastapi.testclient import TestClient

from constellation import api as api_mod
from constellation.api import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_meta_lists_channels():
    r = client.get("/meta")
    assert r.status_code == 200
    body = r.json()
    assert "bus_voltage_v" in body["channels"]
    assert "power" in body["subsystems"]


def test_fleet_health(monkeypatch):
    monkeypatch.setattr(api_mod.db, "fleet_health", lambda: {"satellites": 3})
    r = client.get("/fleet/health")
    assert r.status_code == 200
    assert r.json()["satellites"] == 3


def test_series_rejects_unknown_channel():
    r = client.get("/satellites/HEL-0001/series", params={"channel": "nope"})
    assert r.status_code == 400


def test_series_ok(monkeypatch):
    monkeypatch.setattr(
        api_mod.db,
        "satellite_series",
        lambda sat, ch, limit: [{"ts": "t", "value": 1.0, "is_anomaly": 0}],
    )
    r = client.get(
        "/satellites/HEL-0001/series",
        params={"channel": "snr_db", "limit": 1},
    )
    assert r.status_code == 200
    assert r.json()["channel"] == "snr_db"
    assert len(r.json()["points"]) == 1


def test_top_anomalies(monkeypatch):
    monkeypatch.setattr(
        api_mod.db,
        "top_anomalous",
        lambda limit: [{"sat_id": "HEL-0001", "anomalous_samples": 5, "total_samples": 10}],
    )
    r = client.get("/anomalies/top", params={"limit": 1})
    assert r.status_code == 200
    assert r.json()["satellites"][0]["sat_id"] == "HEL-0001"


def test_billing(monkeypatch):
    monkeypatch.setattr(
        api_mod.metering, "billing_summary", lambda: [{"tenant_id": "t", "charge_usd": 1.0}]
    )
    r = client.get("/billing/summary")
    assert r.status_code == 200
    assert r.json()["tenants"][0]["charge_usd"] == 1.0
