# Architecture

`constellation` is the **data plane** of the Heliosnet ground system: it
generates simulated satellite telemetry, moves it through a streaming pipeline
into a time-series store, detects anomalies with a real ML model, and serves a
query/metering API to a React ops console.

```
                         ┌──────────────────────────────────────────────┐
                         │            constellation (data plane)          │
                         │                                                │
  simulated fleet        │   produce.py            ingest.py              │
  ~2,400 sats     ┌──────┴─────┐   ┌──────────┐   ┌──────────────┐        │
  (generator.py)  │ telemetry  │──▶│ Redpanda │──▶│  consumer +  │        │
  labelled        │ generator  │   │  (Kafka) │   │  batch write │        │
  anomalies       └──────┬─────┘   └──────────┘   └──────┬───────┘        │
                         │                                │                │
                         │                                ▼                │
                         │                      ┌────────────────────┐     │
                         │                      │    TimescaleDB     │     │
                         │   hypertable (1-min chunks) ─ continuous   │     │
                         │   aggregate (30s rollup) ─ retention 7d    │     │
                         │                      └─────────┬──────────┘     │
                         │                                │                │
                         │   anomaly.py            db.py  │  metering.py    │
                         │   IsolationForest       query  │  usage ledger   │
                         │   (window features)            ▼                │
                         │                      ┌────────────────────┐     │
                         │                      │  FastAPI  (api.py)  │     │
                         │                      └─────────┬──────────┘     │
                         └────────────────────────────────┼────────────────┘
                                                           ▼
                                              ┌────────────────────────┐
                                              │ React + TypeScript      │
                                              │ ops console (console/)  │
                                              │ fleet health · drilldown│
                                              │ anomalies · billing      │
                                              └────────────────────────┘
```

## Components

| Module | Responsibility |
|---|---|
| `schema.py` | Single source of truth: channels, subsystems, anomaly taxonomy. Every other component derives its columns from here. |
| `generator.py` | Deterministic, vectorised telemetry with diurnal/orbital structure, per-satellite offsets, and three injectable, **labelled** anomaly classes. |
| `produce.py` / `ingest.py` | Stream telemetry to Redpanda; consume, batch-insert into TimescaleDB, meter usage, refresh the rollup. |
| `db.py` | Generates all DDL from `schema.py` (hypertable, continuous aggregate, retention) and serves the query/analytics layer. |
| `features.py` | Window-level feature extraction with satellite-level train/test split (no leakage). |
| `anomaly.py` | Unsupervised IsolationForest detector + an explainable forecast-residual baseline. |
| `eval.py` | Trains, evaluates on held-out satellites, and writes real metrics (`metrics.json`, `EVAL.md`). |
| `metering.py` | Tenants, an append-only usage ledger, and a billing rollup. |
| `api.py` | FastAPI read API consumed by the console. |
| `console/` | React + TypeScript ops console (dependency-free SVG charts). |

## The "petabyte pattern" at demo scale

The store demonstrates the shape of a large telemetry system without the
hardware:

- **Time partitioning** — `telemetry` is a hypertable with 1-minute chunks.
- **Downsampling / rollups** — a continuous aggregate (`telemetry_rollup_30s`)
  materialises 30-second per-satellite summaries; the "top anomalous" query is
  served from this tier, not the raw rows.
- **Hot/cold tiering** — a 7-day retention policy expires raw telemetry while
  rollups persist.

## Determinism

All randomness is seeded (`GenConfig.seed`, `DetectorConfig.seed`). The same seed
produces byte-identical telemetry and identical evaluation metrics on any
machine — which is why the headline numbers in the README are reproducible and
guarded by a CI quality gate.
