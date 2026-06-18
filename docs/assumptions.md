# Assumptions & threat model (data plane)

## What is simulated vs. real

- **Simulated input:** the telemetry itself. There is no physical constellation;
  `generator.py` synthesises plausible time-series with orbital/diurnal structure
  and injects three labelled anomaly classes. This is stated plainly because the
  *honesty* of the result depends on it.
- **Real everything else:** the streaming pipeline (Redpanda), the time-series
  store (TimescaleDB hypertable + continuous aggregate + retention), the anomaly
  model (scikit-learn IsolationForest), the API (FastAPI), and the console
  (React/TS) all run for real. Every metric in the README is produced by running
  the code, never written by hand.

## Trust boundaries (relevant to the wider suite)

The data plane assumes telemetry is authentic. In a real ground system it is not:
an attacker who can write to the telemetry stream can move what the operators and
the downstream agents see. That boundary is exactly what the sibling projects
address:

- **`aegis`** authenticates the command path (Ed25519 signed envelopes, replay
  protection) and treats **poisoned telemetry as an injection vector** into the
  agents that consume this data.
- **`groundstation`** consumes this API through MCP under a human-in-the-loop
  approval gate, so no autonomous action is taken on unverified telemetry.

Within `constellation` itself the security posture is intentionally minimal
(open CORS for the demo console, no authn on the read API). Hardening — mTLS,
per-tenant authz, network policy — is owned by `aegis` and `liftoff`, and is
called out here rather than silently assumed.

## Known limitations

- The stream processor is a batching Python consumer, not Flink/Spark. It
  demonstrates the rollup/tiering *pattern*; a production deployment would swap
  in a real stream processor behind the same topic.
- Demo scale is 300 satellites / 10 minutes by default (`FLEET_CONFIG` carries
  the ~2,400-satellite profile). The storage design — partitioning, rollups,
  retention — is the part that generalises, not the row count.
