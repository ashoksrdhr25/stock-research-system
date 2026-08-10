"use client";

import { useState } from "react";

export const money = (value: number | null, digits = 2) =>
  value === null
    ? "Pending"
    : `$${value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export const percent = (value: number | null, digits = 1) =>
  value === null
    ? "Pending"
    : `${(value * 100).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;

export const compactNumber = (value: number | null, suffix = "") =>
  value === null ? "Pending" : `${value.toLocaleString("en-US", { maximumFractionDigits: 1 })}${suffix}`;

export function StatusPill({ value }: { value: string }) {
  const normalized = value.toLowerCase();
  const tone =
    normalized === "avoid" || normalized === "not credible" || normalized === "no technical entry"
      || normalized.includes("blocked") || normalized.includes("fail") || normalized.includes("miss") || normalized.includes("do not")
      ? "negative"
      : normalized === "watch" || normalized === "medium" || normalized.includes("wait for") || normalized.includes("bull case only")
        || normalized.includes("partial") || normalized.includes("low") || normalized.includes("review")
        ? "caution"
        : normalized === "buy" || normalized === "high" || normalized === "credible" || normalized === "entry supported"
          || normalized.includes("complete") || normalized === "ok" || normalized.includes("beat") || normalized.includes("guide_up")
          ? "positive"
          : "neutral";
  return <span className={`status-pill ${tone}`}>{value || "Pending"}</span>;
}

type ChartDatum = { label: string; [key: string]: string | number | null };
type ChartSeries = { key: string; label: string; color: string };

export function LineChart({
  data,
  series,
  valueFormatter = (value) => money(value),
  ariaLabel,
}: {
  data: ChartDatum[];
  series: ChartSeries[];
  valueFormatter?: (value: number | null) => string;
  ariaLabel: string;
}) {
  const [visible, setVisible] = useState(() => new Set(series.map((item) => item.key)));
  const [hovered, setHovered] = useState<number | null>(null);
  const activeSeries = series.filter((item) => visible.has(item.key));
  const values = data.flatMap((row) =>
    activeSeries.map((item) => (typeof row[item.key] === "number" ? (row[item.key] as number) : null)).filter((value): value is number => value !== null),
  );
  const minimum = Math.min(...values, 0);
  const maximum = Math.max(...values, 1);
  const padding = Math.max((maximum - minimum) * 0.12, maximum * 0.05, 1);
  const yMin = Math.max(0, minimum - padding);
  const yMax = maximum + padding;
  const width = 920;
  const height = 320;
  const left = 66;
  const right = 24;
  const top = 18;
  const bottom = 48;
  const innerWidth = width - left - right;
  const innerHeight = height - top - bottom;
  const x = (index: number) => left + (data.length <= 1 ? 0 : (index / (data.length - 1)) * innerWidth);
  const y = (value: number) => top + ((yMax - value) / (yMax - yMin || 1)) * innerHeight;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((portion) => yMin + (yMax - yMin) * portion);
  const labelStep = Math.max(1, Math.ceil(data.length / 6));

  return (
    <div className="chart-shell">
      <div className="chart-legend" aria-label="Chart series controls">
        {series.map((item) => (
          <button
            className="legend-toggle"
            type="button"
            key={item.key}
            aria-pressed={visible.has(item.key)}
            onClick={() =>
              setVisible((current) => {
                const next = new Set(current);
                if (next.has(item.key) && next.size > 1) next.delete(item.key);
                else next.add(item.key);
                return next;
              })
            }
          >
            <span className="legend-swatch" style={{ backgroundColor: item.color }} />
            {item.label}
          </button>
        ))}
      </div>
      <div className="chart-canvas">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="chart-gridline" x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} />
              <text className="chart-axis-label" x={left - 10} y={y(tick) + 4} textAnchor="end">
                {valueFormatter(tick)}
              </text>
            </g>
          ))}
          {data.map((row, index) =>
            index % labelStep === 0 || index === data.length - 1 ? (
              <text key={row.label} className="chart-axis-label" x={x(index)} y={height - 18} textAnchor="middle">
                {row.label.slice(5)}
              </text>
            ) : null,
          )}
          {activeSeries.map((item) => {
            const points = data
              .map((row, index) => (typeof row[item.key] === "number" ? `${x(index)},${y(row[item.key] as number)}` : ""))
              .filter(Boolean)
              .join(" ");
            return <polyline key={item.key} points={points} fill="none" stroke={item.color} strokeWidth="3" strokeLinejoin="round" />;
          })}
          {data.map((row, index) => (
            <rect
              key={`${row.label}-${index}`}
              x={x(index) - Math.max(6, innerWidth / data.length / 2)}
              y={top}
              width={Math.max(12, innerWidth / data.length)}
              height={innerHeight}
              fill="transparent"
              tabIndex={0}
              onMouseEnter={() => setHovered(index)}
              onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(index)}
              onBlur={() => setHovered(null)}
            >
              <title>{`${row.label}: ${activeSeries.map((item) => `${item.label} ${valueFormatter(typeof row[item.key] === "number" ? (row[item.key] as number) : null)}`).join(", ")}`}</title>
            </rect>
          ))}
          {hovered !== null ? (
            <line className="chart-crosshair" x1={x(hovered)} x2={x(hovered)} y1={top} y2={top + innerHeight} />
          ) : null}
        </svg>
        {hovered !== null ? (
          <div className="chart-tooltip" style={{ left: `${(x(hovered) / width) * 100}%` }}>
            <strong>{data[hovered].label}</strong>
            {activeSeries.map((item) => (
              <span key={item.key}>
                <i style={{ backgroundColor: item.color }} />
                {item.label}: {valueFormatter(typeof data[hovered][item.key] === "number" ? (data[hovered][item.key] as number) : null)}
              </span>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function FinancialTrend({
  periods,
  rows,
}: {
  periods: string[];
  rows: Array<{ metric: string; values: Array<number | null> }>;
}) {
  const preferred = rows.find((row) => row.metric === "Revenue ($mm)")?.metric || rows[0]?.metric || "";
  const [metric, setMetric] = useState(preferred);
  const selected = rows.find((row) => row.metric === metric) || rows[0];
  const maximum = Math.max(...(selected?.values || []).map((value) => Math.abs(value || 0)), 1);
  return (
    <div className="financial-trend">
      <div className="figure-toolbar">
        <div>
          <span className="eyebrow">Selected metric</span>
          <strong>{selected?.metric}</strong>
        </div>
        <label className="select-control">
          <span>Metric</span>
          <select value={metric} onChange={(event) => setMetric(event.target.value)}>
            {rows.map((row) => <option key={row.metric}>{row.metric}</option>)}
          </select>
        </label>
      </div>
      <div className="bar-figure" role="img" aria-label={`${selected?.metric} by period`}>
        {periods.map((period, index) => {
          const value = selected?.values[index] ?? null;
          const magnitude = Math.max(4, (Math.abs(value || 0) / maximum) * 100);
          return (
            <div className="bar-column" key={period}>
              <div className="bar-value">{value === null ? "-" : value.toLocaleString("en-US", { maximumFractionDigits: 1 })}</div>
              <div className="vertical-track"><div className={value !== null && value < 0 ? "negative" : "positive"} style={{ height: `${magnitude}%` }} /></div>
              <div className="bar-period">{period}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ReturnBars({ rows }: { rows: Array<{ label: string; value: number | null; tone?: string }> }) {
  const max = Math.max(...rows.map((row) => Math.abs(row.value || 0)), 0.01);
  return (
    <div className="return-bars">
      {rows.map((row, index) => (
        <div className="return-row" key={`${row.label || "unlabeled"}-${index}`}>
          <span>{row.label}</span>
          <div className="return-track"><div className={row.tone || ((row.value || 0) >= 0 ? "positive" : "negative")} style={{ width: `${Math.max(2, (Math.abs(row.value || 0) / max) * 100)}%` }} /></div>
          <strong className={(row.value || 0) >= 0 ? "number-positive" : "number-negative"}>{percent(row.value)}</strong>
        </div>
      ))}
    </div>
  );
}

export function PriceLadder({ levels }: { levels: Array<{ label: string; value: number | null; tone: string }> }) {
  const usable = levels.filter((level): level is { label: string; value: number; tone: string } => level.value !== null);
  const minimum = Math.min(...usable.map((level) => level.value));
  const maximum = Math.max(...usable.map((level) => level.value));
  const span = maximum - minimum || 1;
  return (
    <div className="price-ladder" aria-label="Valuation price ladder">
      <div className="ladder-line" />
      {usable.map((level) => (
        <div className={`ladder-point ${level.tone}`} key={level.label} style={{ left: `${((level.value - minimum) / span) * 94 + 3}%` }}>
          <span className="ladder-dot" />
          <span>{level.label}</span>
          <strong>{money(level.value)}</strong>
        </div>
      ))}
    </div>
  );
}

export function Sparkline({ values, color = "#1f5d4c" }: { values: Array<number | null>; color?: string }) {
  const clean = values.map((value) => value ?? 0);
  const min = Math.min(...clean);
  const max = Math.max(...clean);
  const span = max - min || 1;
  const points = clean.map((value, index) => `${(index / Math.max(1, clean.length - 1)) * 96 + 2},${42 - ((value - min) / span) * 34}`).join(" ");
  return (
    <svg className="sparkline" viewBox="0 0 100 48" aria-hidden="true">
      <polyline points={points} fill="none" stroke={color} strokeWidth="3" strokeLinejoin="round" />
    </svg>
  );
}
