// Thin typed client for the constellation FastAPI layer.

const BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export interface FleetHealth {
  satellites: number;
  anomalous_now: number;
  avg_battery_soc_pct: number | null;
  avg_battery_temp_c: number | null;
  avg_snr_db: number | null;
  subsystems: string[];
}

export interface AnomalousSat {
  sat_id: string;
  anomalous_samples: number;
  total_samples: number;
}

export interface SeriesPoint {
  ts: string;
  value: number;
  is_anomaly: number;
}

export interface SeriesResponse {
  sat_id: string;
  channel: string;
  points: SeriesPoint[];
}

export interface TenantBilling {
  tenant_id: string;
  name: string;
  plan: string;
  samples_ingested: number;
  price_per_million_samples: number;
  charge_usd: number;
}

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json() as Promise<T>;
}

export const api = {
  fleetHealth: () => getJSON<FleetHealth>("/fleet/health"),
  meta: () => getJSON<{ channels: string[]; subsystems: string[] }>("/meta"),
  topAnomalies: (limit = 10) =>
    getJSON<{ satellites: AnomalousSat[] }>(`/anomalies/top?limit=${limit}`),
  series: (sat: string, channel: string, limit = 600) =>
    getJSON<SeriesResponse>(
      `/satellites/${encodeURIComponent(sat)}/series?channel=${channel}&limit=${limit}`,
    ),
  billing: () => getJSON<{ tenants: TenantBilling[] }>("/billing/summary"),
};
