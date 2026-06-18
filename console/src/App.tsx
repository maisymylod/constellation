import { useEffect, useState } from "react";
import {
  AnomalousSat,
  FleetHealth,
  SeriesResponse,
  TenantBilling,
  api,
} from "./api";
import { LineChart } from "./LineChart";

const DRILLDOWN_CHANNELS = [
  "temp_battery_c",
  "snr_db",
  "attitude_error_deg",
  "battery_soc_pct",
  "downlink_mbps",
];

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="card stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

export default function App() {
  const [health, setHealth] = useState<FleetHealth | null>(null);
  const [anoms, setAnoms] = useState<AnomalousSat[]>([]);
  const [billing, setBilling] = useState<TenantBilling[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<string | null>(null);
  const [channel, setChannel] = useState(DRILLDOWN_CHANNELS[0]);
  const [series, setSeries] = useState<SeriesResponse | null>(null);

  useEffect(() => {
    Promise.all([api.fleetHealth(), api.topAnomalies(10), api.billing()])
      .then(([h, a, b]) => {
        setHealth(h);
        setAnoms(a.satellites);
        setBilling(b.tenants);
        if (a.satellites[0]) setSelected(a.satellites[0].sat_id);
      })
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (!selected) return;
    api
      .series(selected, channel, 600)
      .then(setSeries)
      .catch((e) => setError(String(e)));
  }, [selected, channel]);

  if (error)
    return (
      <div className="app">
        <h1>Heliosnet Ops Console</h1>
        <div className="card error">
          API unreachable: {error}. Is the stack up? <code>make demo</code>
        </div>
      </div>
    );

  return (
    <div className="app">
      <header>
        <h1>Heliosnet — Ops Console</h1>
        <span className="muted">~2,400-satellite LEO constellation (simulated)</span>
      </header>

      <section className="stats">
        <StatCard label="Satellites" value={health ? String(health.satellites) : "…"} />
        <StatCard
          label="Anomalous now"
          value={health ? String(health.anomalous_now) : "…"}
        />
        <StatCard
          label="Avg battery SoC"
          value={health?.avg_battery_soc_pct != null ? `${health.avg_battery_soc_pct}%` : "…"}
        />
        <StatCard
          label="Avg battery temp"
          value={health?.avg_battery_temp_c != null ? `${health.avg_battery_temp_c}°C` : "…"}
        />
        <StatCard
          label="Avg SNR"
          value={health?.avg_snr_db != null ? `${health.avg_snr_db} dB` : "…"}
        />
      </section>

      <div className="grid">
        <section className="card">
          <h2>Top anomalous satellites</h2>
          <table>
            <thead>
              <tr>
                <th>Satellite</th>
                <th>Anomalous</th>
                <th>Total</th>
                <th>%</th>
              </tr>
            </thead>
            <tbody>
              {anoms.map((s) => (
                <tr
                  key={s.sat_id}
                  className={s.sat_id === selected ? "sel" : ""}
                  onClick={() => setSelected(s.sat_id)}
                >
                  <td>{s.sat_id}</td>
                  <td>{s.anomalous_samples}</td>
                  <td>{s.total_samples}</td>
                  <td>{((100 * s.anomalous_samples) / s.total_samples).toFixed(0)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="card">
          <h2>
            Drilldown — {selected ?? "—"}
            <select value={channel} onChange={(e) => setChannel(e.target.value)}>
              {DRILLDOWN_CHANNELS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </h2>
          {series ? <LineChart points={series.points} /> : <div className="muted">…</div>}
          <p className="muted">Red points are samples labelled anomalous (ground truth).</p>
        </section>
      </div>

      <section className="card">
        <h2>Usage &amp; billing</h2>
        <table>
          <thead>
            <tr>
              <th>Tenant</th>
              <th>Plan</th>
              <th>Samples ingested</th>
              <th>$ / 1M</th>
              <th>Charge (USD)</th>
            </tr>
          </thead>
          <tbody>
            {billing.map((t) => (
              <tr key={t.tenant_id}>
                <td>{t.name}</td>
                <td>{t.plan}</td>
                <td>{t.samples_ingested.toLocaleString()}</td>
                <td>${t.price_per_million_samples.toFixed(2)}</td>
                <td>${t.charge_usd.toFixed(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
