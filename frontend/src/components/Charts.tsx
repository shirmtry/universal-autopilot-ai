import { useId } from "react";
import { num } from "../lib/format";

const CHART_COLORS = ["#22d3ee", "#3b82f6", "#a78bfa", "#34d399", "#fbbf24", "#f472b6"];

export interface Series {
  name: string;
  color?: string;
  values: number[];
}

export function LineChart({
  series,
  height = 190,
  unit = "",
  digits = 1,
  fill = true,
}: {
  series: Series[];
  height?: number;
  unit?: string;
  digits?: number;
  fill?: boolean;
}) {
  const gradientId = useId().replace(/:/g, "");
  const width = 640;
  const pad = { left: 42, right: 14, top: 14, bottom: 24 };
  const values = series.flatMap((item) => item.values).filter((value) => Number.isFinite(value));
  const minValue = values.length ? Math.min(...values) : 0;
  const maxValue = values.length ? Math.max(...values) : 1;
  const span = maxValue - minValue || 1;
  const low = minValue - span * 0.08;
  const high = maxValue + span * 0.08;
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const toX = (index: number, count: number) => pad.left + (count <= 1 ? plotW / 2 : (index / (count - 1)) * plotW);
  const toY = (value: number) => pad.top + (1 - (value - low) / (high - low)) * plotH;

  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img">
      {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
        const y = pad.top + ratio * plotH;
        const value = high - ratio * (high - low);
        return (
          <g key={ratio}>
            <line x1={pad.left} x2={width - pad.right} y1={y} y2={y} className="chart-grid" />
            <text x={pad.left - 8} y={y + 3} textAnchor="end" className="chart-axis">
              {value.toFixed(value >= 100 ? 0 : 1)}
            </text>
          </g>
        );
      })}
      {series.map((item, index) => {
        if (item.values.length === 0) return null;
        const color = item.color ?? CHART_COLORS[index % CHART_COLORS.length];
        const points = item.values
          .map((value, pointIndex) => `${toX(pointIndex, item.values.length).toFixed(1)},${toY(value).toFixed(1)}`)
          .join(" ");
        const area = [
          `${pad.left},${pad.top + plotH}`,
          ...item.values.map((value, pointIndex) => `${toX(pointIndex, item.values.length).toFixed(1)},${toY(value).toFixed(1)}`),
          `${toX(item.values.length - 1, item.values.length)},${pad.top + plotH}`,
        ].join(" ");
        return (
          <g key={item.name}>
            {fill && (
              <polygon points={area} fill={`url(#${gradientId}-${index})`} opacity={0.55} />
            )}
            <defs>
              <linearGradient id={`${gradientId}-${index}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity="0.35" />
                <stop offset="100%" stopColor={color} stopOpacity="0" />
              </linearGradient>
            </defs>
            <polyline points={points} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            <circle cx={toX(item.values.length - 1, item.values.length)} cy={toY(item.values[item.values.length - 1])} r={3} fill={color} />
          </g>
        );
      })}
      {values.length === 0 && (
        <text x={width / 2} y={height / 2} textAnchor="middle" className="chart-empty">
          No samples
        </text>
      )}
      <text x={width - pad.right} y={height - 6} textAnchor="end" className="chart-axis">
        {series.length > 0 && series[0].values.length > 1
          ? `${series[0].values.length} samples · ${num(maxValue, digits)}${unit} max`
          : ""}
      </text>
    </svg>
  );
}

export function Sparkline({
  values,
  color = "#22d3ee",
  height = 46,
}: {
  values: number[];
  color?: string;
  height?: number;
}) {
  const width = 160;
  const valid = values.filter((value) => Number.isFinite(value));
  if (valid.length < 2) return <span className="sparkline-empty" style={{ height }} />;
  const min = Math.min(...valid);
  const max = Math.max(...valid);
  const span = max - min || 1;
  const points = valid
    .map((value, index) => {
      const x = (index / (valid.length - 1)) * width;
      const y = height - 4 - ((value - min) / span) * (height - 8);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points} fill="none" stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function BarList({
  items,
  unit = "",
  maxOverride,
}: {
  items: Array<{ label: string; value: number; hint?: string; tone?: string }>;
  unit?: string;
  maxOverride?: number;
}) {
  const max = maxOverride ?? Math.max(1, ...items.map((item) => item.value));
  if (items.length === 0) return <div className="chart-empty-block">No data</div>;
  return (
    <div className="bar-list">
      {items.map((item) => (
        <div className="bar-row" key={item.label}>
          <span className="bar-label" title={item.label}>{item.label}</span>
          <span className="bar-track">
            <span
              className={`bar-fill ${item.tone ? `bar-${item.tone}` : ""}`}
              style={{ width: `${Math.min(100, (item.value / max) * 100)}%` }}
            />
          </span>
          <span className="bar-value">
            {num(item.value, item.value % 1 === 0 ? 0 : 1)}
            {unit}
            {item.hint && <em>{item.hint}</em>}
          </span>
        </div>
      ))}
    </div>
  );
}

export function Donut({
  value,
  label,
  sublabel,
  tone = "#22d3ee",
  size = 132,
}: {
  value: number;
  label: string;
  sublabel?: string;
  tone?: string;
  size?: number;
}) {
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.min(100, Math.max(0, value));
  return (
    <div className="donut" style={{ width: size, height: size }}>
      <svg viewBox="0 0 132 132" aria-hidden="true">
        <circle cx="66" cy="66" r={radius} fill="none" stroke="#1b2940" strokeWidth="12" />
        <circle
          cx="66"
          cy="66"
          r={radius}
          fill="none"
          stroke={tone}
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={`${(clamped / 100) * circumference} ${circumference}`}
          transform="rotate(-90 66 66)"
        />
      </svg>
      <div className="donut-center">
        <strong>{label}</strong>
        {sublabel && <span>{sublabel}</span>}
      </div>
    </div>
  );
}

export function ScatterChart({
  points,
  xLabel,
  yLabel,
}: {
  points: Array<{ x: number; y: number; label: string; color?: string }>;
  xLabel: string;
  yLabel: string;
}) {
  const width = 640;
  const height = 250;
  const pad = { left: 48, right: 18, top: 16, bottom: 34 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  if (points.length === 0) {
    return <div className="chart-empty-block">No data</div>;
  }
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  const yMin = Math.min(...ys);
  const yMax = Math.max(...ys);
  const xSpan = xMax - xMin || 1;
  const ySpan = yMax - yMin || 1;
  const px = (value: number) => pad.left + ((value - xMin) / xSpan) * plotW;
  const py = (value: number) => pad.top + (1 - (value - yMin) / ySpan) * plotH;
  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img">
      {[0, 0.5, 1].map((ratio) => (
        <g key={`y-${ratio}`}>
          <line x1={pad.left} x2={width - pad.right} y1={pad.top + ratio * plotH} y2={pad.top + ratio * plotH} className="chart-grid" />
          <text x={pad.left - 8} y={pad.top + ratio * plotH + 3} textAnchor="end" className="chart-axis">
            {(yMax - ratio * ySpan).toFixed(0)}
          </text>
        </g>
      ))}
      {[0, 0.5, 1].map((ratio) => (
        <text key={`x-${ratio}`} x={pad.left + ratio * plotW} y={height - 12} textAnchor={ratio === 0 ? "start" : ratio === 1 ? "end" : "middle"} className="chart-axis">
          {(xMin + ratio * xSpan).toFixed(1)}
        </text>
      ))}
      {points.map((point) => (
        <g key={point.label}>
          <circle cx={px(point.x)} cy={py(point.y)} r={5} fill={point.color ?? "#22d3ee"} opacity={0.85} />
          <circle cx={px(point.x)} cy={py(point.y)} r={9} fill="none" stroke={point.color ?? "#22d3ee"} opacity={0.25} />
          <title>{`${point.label} · ${point.x.toFixed(2)} · ${point.y.toFixed(1)}`}</title>
        </g>
      ))}
      <text x={width - pad.right} y={height - 12} textAnchor="end" className="chart-axis">{xLabel} →</text>
      <text x={12} y={pad.top + 4} className="chart-axis" transform={`rotate(-90 12 ${pad.top + 4})`} textAnchor="end">{yLabel} →</text>
    </svg>
  );
}

export function Legend({ items }: { items: Array<{ name: string; color: string }> }) {
  return (
    <div className="legend">
      {items.map((item) => (
        <span key={item.name} className="legend-item">
          <i style={{ background: item.color }} />
          {item.name}
        </span>
      ))}
    </div>
  );
}