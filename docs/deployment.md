# Deployment and configuration

constellation runs as four processes: a TimescaleDB store, a Redpanda (Kafka API)
broker, the FastAPI query/metering service, and the console SPA. `docker-compose
up` brings up all four for local use; in production each is deployed separately
and wired together with the environment variables below.

## Configuration (environment variables)

Generation and detector parameters are code-level defaults in
`src/constellation/config.py` (seeded for reproducibility). The runtime wiring is
environment-driven:

| Variable | Default | Used by | Purpose |
| --- | --- | --- | --- |
| `KAFKA_BOOTSTRAP` | `localhost:19092` | producer, consumer | Kafka/Redpanda bootstrap server(s) |
| `TELEMETRY_TOPIC` | `heliosnet.telemetry` | producer, consumer | telemetry topic name |
| `PG_DSN` | `postgresql://heliosnet:heliosnet@localhost:5544/heliosnet` | consumer, API | TimescaleDB connection string |

The API is served with `uvicorn constellation.api:app --port 8000`; set
`--host`/`--port` to bind elsewhere.

## Services and ports (docker-compose)

| Service | Image | Host port | Notes |
| --- | --- | --- | --- |
| `timescaledb` | `timescale/timescaledb:2.17.2-pg16` | `5544` -> 5432 | 5544 avoids clashing with a local Postgres on 5432 |
| `redpanda` | `redpandadata/redpanda:v24.2.7` | `19092` | external Kafka listener |
| `api` | (this repo) | `8000` | FastAPI query + metering |
| `console` | (this repo) | `5173` | Vite SPA |

## Run order

1. Start the broker and database (`timescaledb`, `redpanda`).
2. Run the producer to publish telemetry to `TELEMETRY_TOPIC`.
3. Run the consumer to ingest into TimescaleDB.
4. Start the API; point the console at it.

When running outside compose, set `KAFKA_BOOTSTRAP` and `PG_DSN` to the real
broker and database endpoints for every process that talks to them.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `connection refused` to `localhost:5544` | TimescaleDB not up, or `PG_DSN` points at the wrong host/port | start the `timescaledb` service; confirm `PG_DSN` host and port (5544 locally) |
| Producer/consumer hangs or `NoBrokersAvailable` | broker not reachable at `KAFKA_BOOTSTRAP` | start `redpanda`; use the external listener `localhost:19092`, not `9092` |
| Consumer runs but the API returns no rows | producer and consumer used different `TELEMETRY_TOPIC` values | set the same `TELEMETRY_TOPIC` for both |
| API `500` on a query | database reachable but not migrated / empty | run the consumer first so the hypertable exists and has data |
| Port already in use (5544 / 19092 / 8000 / 5173) | another process or a prior compose stack is bound | stop the other process, or remap the host port in `docker-compose.yml` |

For the full multi-target deployment of the whole Heliosnet suite (cloud,
on-prem, air-gapped), see the `liftoff` repo.
