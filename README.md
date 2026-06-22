# constellation — Heliosnet ground-system data plane

[![CI](https://github.com/maisymylod/constellation/actions/workflows/ci.yml/badge.svg)](https://github.com/maisymylod/constellation/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

The **data plane** of the Heliosnet ground system: it generates simulated
telemetry for a ~2,400-satellite LEO constellation, streams it through
Redpanda (Kafka) into TimescaleDB, detects anomalies with a real unsupervised
model, and serves a query/metering API to a React + TypeScript ops console.

Runs end to end with **one command**. Every number below is produced by running
the code — see [What's real vs. simulated](#whats-real-vs-simulated).

![Heliosnet ops console](docs/img/console.png)

## Quickstart

```bash
make demo      # build + start the full stack, load real data, serve the console
```

Then open:

- **Ops console** — http://localhost:5173
- **API docs** — http://localhost:8000/docs

No Docker? The ML headline runs with zero infrastructure:

```bash
make install   # pip install -e ".[dev]"
make eval      # writes artifacts/metrics.json and artifacts/EVAL.md
make test      # tests + quality gate
```

## What it does

- **Telemetry generator** — ~2,400 satellites across power, thermal, ADCS, link,
  and payload subsystems, with orbital/diurnal structure and three injectable,
  **ground-truth-labelled** anomaly classes (attitude drift, comms dropout,
  thermal runaway). Fully seeded and deterministic.
- **Streaming ingestion** — Redpanda topic → batching consumer → TimescaleDB,
  keyed by satellite so a partition holds a satellite's ordered history.
- **Time-series store** — a hypertable (time partitioning), a continuous
  aggregate (30s rollups / downsampling), and a 7-day retention policy
  (hot/cold tiering): the petabyte *pattern* at demo scale.
- **Anomaly detection** — an unsupervised IsolationForest over window features,
  evaluated against the ground-truth labels on satellites it never saw at
  training. Forecast-residual baseline included for explainability.
- **Query / analytics API** — FastAPI: fleet health, per-satellite drilldown,
  top anomalies (served from the rollup tier), and a billing summary.
- **Ops console** — React + TypeScript: live fleet stats, an anomaly leaderboard,
  per-channel drilldown charts (anomalous samples in red), and a tenant
  usage/billing surface.

See [docs/architecture.md](docs/architecture.md) for the full diagram.

## Real results

Produced by `make eval` (deterministic, seed 42). Regenerated and checked in CI.

**Anomaly detection — held-out test satellites (unsupervised):**

| Metric | Value |
|---|---|
| Precision | **0.650** |
| Recall | **0.808** |
| F1 | **0.720** |

Confusion matrix (1,800 test windows): TP 76 · FP 41 · TN 1,665 · FN 18.

**Dataset (default demo profile):**

| | |
|---|---|
| Satellites | 300 (profile scales to ~2,400) |
| Telemetry records | 180,000 |
| Feature windows | 6,000 (1,800 held out for test) |
| Anomalous windows | 273 |

The detector is **unsupervised** — labels are used only to measure it, never to
train it — and the train/test split is at the *satellite* level, so no satellite
leaks across the split. Full breakdown in [artifacts/EVAL.md](artifacts/EVAL.md)
after running `make eval`.

## What's real vs. simulated

- **Simulated:** the telemetry. There is no physical constellation; inputs are
  synthesised (and labelled) by `generator.py`.
- **Real:** the streaming pipeline, the TimescaleDB storage design, the ML model
  and its metrics, the API, and the console. No metric in this README is
  hand-written.

Trust boundaries and known limitations (e.g. the stream processor is a batching
Python consumer, not Flink) are documented in
[docs/assumptions.md](docs/assumptions.md).

## Quality gate (CI)

GitHub Actions runs three jobs; the build fails on regression:

- **Python** — full test suite + a quality gate: detection **recall ≥ 0.70** and
  **F1 ≥ 0.60**, plus a **coverage floor (≥ 65%)**.
- **Console** — TypeScript typecheck + production build.
- **Schema** — fails if `sql/init.sql` drifts from the code-generated DDL
  (`scripts/gen_sql.sh`); the schema has a single source of truth in
  `schema.py`.

## Tech

Python · scikit-learn · pandas/numpy · FastAPI · Redpanda (Kafka) ·
TimescaleDB · React + TypeScript + Vite · Docker Compose · GitHub Actions.

## Deployment and configuration

Environment variables (`KAFKA_BOOTSTRAP`, `TELEMETRY_TOPIC`, `PG_DSN`), the
docker-compose services and ports, run order, and a troubleshooting table are in
[docs/deployment.md](docs/deployment.md).

## Project layout

```
src/constellation/   generator · features · anomaly · eval · db · ingest · produce · api · metering
console/             React + TypeScript ops console (Vite)
sql/init.sql         generated TimescaleDB schema (hypertable · rollup · retention)
tests/               unit tests + quality gate
docs/                architecture · assumptions/threat model
```

## Capabilities demonstrated

| Capability | Where in the code |
|---|---|
| **Streaming data engineering** — high-rate ingestion pipelines | `produce.py`, `ingest.py`, Redpanda + batched writes, `docker-compose.yml` |
| **Time-series storage at scale** — partitioning, rollups, retention tiering | `db.py`, `sql/init.sql` (hypertable, continuous aggregate, retention) |
| **Anomaly-detection ML** — unsupervised detection with measured precision/recall | `anomaly.py`, `features.py`, `eval.py`, `artifacts/EVAL.md` |
| **Full-stack web** — React/TS front end on a typed API backend | `console/`, `api.py` |
| **Multi-tenant usage metering & billing** — priced plans, usage ledger | `metering.py`, `/billing/summary`, console billing table |
| **Reproducible builds & CI quality gates** — deterministic tests, regression floors | `.github/workflows/ci.yml`, seeded generator, `--cov-fail-under` |

## Part of a larger system

`constellation` is the data plane of a four-project ground-system suite:
the **brains** (`groundstation`), the **shield** (`aegis`), and the **deploy
system** (`liftoff`) build on top of it. Each stands alone and runs on its own.

## License

MIT — see [LICENSE](LICENSE).
