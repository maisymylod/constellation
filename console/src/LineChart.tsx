import { SeriesPoint } from "./api";

// Dependency-free SVG line chart. Anomalous samples are drawn in red so a
// drilldown immediately shows where a satellite went off-nominal.
export function LineChart({
  points,
  height = 220,
}: {
  points: SeriesPoint[];
  height?: number;
}) {
  const width = 720;
  const pad = 32;
  if (points.length === 0) return <div className="muted">no data</div>;

  const ys = points.map((p) => p.value);
  const min = Math.min(...ys);
  const max = Math.max(...ys);
  const span = max - min || 1;

  const x = (i: number) =>
    pad + (i / Math.max(1, points.length - 1)) * (width - 2 * pad);
  const y = (v: number) =>
    height - pad - ((v - min) / span) * (height - 2 * pad);

  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`)
    .join(" ");

  return (
    <svg width={width} height={height} className="chart" role="img">
      <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} className="axis" />
      <line x1={pad} y1={pad} x2={pad} y2={height - pad} className="axis" />
      <text x={pad} y={pad - 8} className="tick">{max.toFixed(2)}</text>
      <text x={pad} y={height - pad + 16} className="tick">{min.toFixed(2)}</text>
      <path d={path} className="line" fill="none" />
      {points.map((p, i) =>
        p.is_anomaly ? (
          <circle key={i} cx={x(i)} cy={y(p.value)} r={2.4} className="anom" />
        ) : null,
      )}
    </svg>
  );
}
