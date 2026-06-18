"""FastAPI query / analytics / metering layer for the ops console.

Read API over the TimescaleDB data plane: fleet health, per-satellite drilldown,
top anomalies (served from the rollup tier), and the billing summary.

    uvicorn constellation.api:app --port 8000
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, db, metering
from .schema import CHANNEL_NAMES, SUBSYSTEMS

app = FastAPI(title="constellation", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo console; tighten per-deploy in liftoff
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/meta")
def meta() -> dict:
    return {"channels": list(CHANNEL_NAMES), "subsystems": list(SUBSYSTEMS)}


@app.get("/fleet/health")
def fleet_health() -> dict:
    try:
        return db.fleet_health()
    except Exception as exc:  # pragma: no cover - surfaced to the console
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/satellites/{sat_id}/series")
def satellite_series(
    sat_id: str,
    channel: str = Query(..., description="telemetry channel name"),
    limit: int = Query(600, ge=1, le=5000),
) -> dict:
    if channel not in CHANNEL_NAMES:
        raise HTTPException(status_code=400, detail=f"unknown channel: {channel}")
    return {
        "sat_id": sat_id,
        "channel": channel,
        "points": db.satellite_series(sat_id, channel, limit),
    }


@app.get("/anomalies/top")
def anomalies_top(limit: int = Query(10, ge=1, le=100)) -> dict:
    return {"satellites": db.top_anomalous(limit)}


@app.get("/billing/summary")
def billing_summary() -> dict:
    return {"tenants": metering.billing_summary()}
