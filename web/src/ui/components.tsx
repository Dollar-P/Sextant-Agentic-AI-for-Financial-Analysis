import { type ReactNode } from "react";
import { Link } from "react-router-dom";
import { num, px, share } from "../lib/format";

const EXCLUDED: Record<string, string> = {
  mock: "mock run: no real model, excluded from headline statistics",
  legacy: "imported legacy prediction (read-only), excluded from headline statistics",
  smoke: "real-model smoke test, excluded from headline statistics",
};

export function Tags({ tags }: { tags: string[] }) {
  if (!tags?.length) return null;
  return (
    <span className="tags">
      {tags.map((t) => (
        <span key={t} className={`tag ${EXCLUDED[t] ? "tag-excluded" : ""}`} title={EXCLUDED[t] ?? t}>
          {t}
        </span>
      ))}
    </span>
  );
}

export function ExcludedNote({ reasons }: { reasons: string[] }) {
  if (!reasons?.length) return null;
  return (
    <p className="note" role="note">
      Excluded from headline statistics ({reasons.join(", ")}).
    </p>
  );
}

export interface Provenance {
  kind?: string;
  snapshot_id?: number | null;
  plugin?: string;
  version?: string;
  params?: Record<string, unknown> | null;
  seed?: number | null;
  inputs?: Record<string, { snapshot_id?: number | null; stage?: string; value?: unknown }>;
  text?: string;
  [k: string]: unknown;
}

/** A value whose provenance opens with one click. */
export function Prov({ children, p, snapshotIds }: {
  children: ReactNode; p: Provenance | null | undefined; snapshotIds?: ReadonlySet<number>;
}) {
  if (!p) return <span title="no provenance recorded">{children}</span>;
  const snapshot = (id: number) => !snapshotIds || snapshotIds.has(id)
    ? <Link to={`/snapshot/${id}`}>Snapshot #{id}</Link>
    : `Snapshot #${id} unavailable`;
  return (
    <details className="prov">
      <summary>{children}</summary>
      <div className="prov-box">
        {p.snapshot_id != null && (
          <div>
            {snapshot(p.snapshot_id)}
            {p.source ? <> · {String(p.source)}</> : null}
          </div>
        )}
        {p.plugin && (
          <div>
            {p.kind ?? "plugin"} <code>{p.plugin}@{p.version}</code>
            {p.seed != null && <> · seed {p.seed}</>}
          </div>
        )}
        {p.params && Object.keys(p.params).length > 0 && (
          <div>
            params <code>{JSON.stringify(p.params)}</code>
          </div>
        )}
        {p.inputs &&
          Object.entries(p.inputs).map(([k, v]) => (
            <div key={k}>
              {k}:{" "}
              {v.snapshot_id != null ? snapshot(v.snapshot_id) : v.stage ? <>stage {v.stage} ({num(v.value)})</> : "No snapshot recorded"}
            </div>
          ))}
        {p.text && <div>{p.text}</div>}
      </div>
    </details>
  );
}

export interface Metric {
  value: number | null;
  n: number;
  lo?: number | null;
  hi?: number | null;
  label?: string;
}

/** value [lo, hi] n=…; below the minimum n it says "insufficient data". */
export function MetricCell({ m, percentage = false }: { m: Metric | null | undefined; percentage?: boolean }) {
  if (!m) return <span className="dim">—</span>;
  const small = (m.label ?? "").includes("insufficient");
  const format = percentage ? (value: number | null) => share(value, 1) : num;
  return (
    <span className="metric-cell">
      {format(m.value)}
      {m.lo != null && m.hi != null && (
        <span className="dim">
          {" "} [{format(m.lo)}, {format(m.hi)}]
        </span>
      )}
      <small>n={m.n}{small && " · insufficient data"}</small>
    </span>
  );
}

export function Loading({ error, loading, retry }: { error: string | null; loading?: boolean; retry?: () => void }) {
  if (error) return <div className="load-error" role="alert"><p>Couldn’t load this data. {error}</p>
    {retry && <button type="button" onClick={retry}>Try again</button>}</div>;
  if (loading) return <div className="loading-state" role="status"><span className="loading-bar" aria-hidden="true" />Loading…</div>;
  return null;
}

export function Raw({ label = "raw", value }: { label?: string; value: unknown }) {
  return (
    <details>
      <summary>{label}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}

// Forecast paths use the saved simulation steps, independent of the market calendar.

export interface FanSeries {
  forecaster: string;
  is_primary: boolean;
  price_now: number | null;
  p10: number | null;
  p50: number | null;
  p90: number | null;
  steps: number | null;
  fan?: { step?: number[]; p10?: number[]; p50?: number[]; p90?: number[] } | null;
}

export function FanChart({ forecasts, actual }: { forecasts: FanSeries[]; actual?: number | null }) {
  const primary = forecasts.find((forecast) => forecast.is_primary);
  const fan = primary?.fan;
  const steps = fan?.step ?? [];
  const points = steps.flatMap((step, i) => {
    const lo = fan?.p10?.[i], mid = fan?.p50?.[i], hi = fan?.p90?.[i];
    return Number.isFinite(step) && lo != null && mid != null && hi != null &&
      [lo, mid, hi].every(Number.isFinite) ? [{ step, lo, mid, hi }] : [];
  });
  if (!primary || points.length < 2) return <p className="dim">No forecast path was saved.</p>;

  const baselines = forecasts.filter((f) => !f.is_primary && f.p50 != null && Number.isFinite(f.p50));
  const end = Math.max(primary.steps ?? 0, ...points.map((p) => p.step));
  const values = [...points.flatMap((p) => [p.lo, p.hi]), ...baselines.map((b) => b.p50!),
    ...(actual != null && Number.isFinite(actual) ? [actual] : [])];
  const lo = Math.min(...values), hi = Math.max(...values);
  const padding = Math.max((hi - lo) * 0.1, 0.01);
  const ticks = Array.from({ length: 5 }, (_, i) => lo - padding + (hi - lo + 2 * padding) * i / 4);
  const left = Math.max(74, ...ticks.map((v) => px(v).length * 13 + 10));
  const x = (step: number) => left + step / Math.max(end, 1) * (716 - left);
  const y = (value: number) => 218 - (value - lo + padding) / (hi - lo + 2 * padding) * 202;
  const path = (points: { step: number }[], values: number[]) =>
    points.map(({ step }, i) => `${i ? "L" : "M"}${x(step).toFixed(2)},${y(values[i]).toFixed(2)}`).join(" ");
  const band = path(points, points.map((p) => p.hi)) +
    path(points.slice().reverse(), points.slice().reverse().map((p) => p.lo)).replace(/^M/, " L") + " Z";

  return (
    <figure className="chart forecast-chart">
      <svg viewBox="0 0 736 250" role="img" aria-label="Saved forecast by model step with P10 to P90 band and median">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={left} x2="716" y1={y(v)} y2={y(v)} className="axis" />
            <text x={left - 8} y={y(v) + 4} className="lbl" textAnchor="end">{px(v)}</text>
          </g>
        ))}
        <path d={band} className="band" />
        <path d={path(points, points.map((p) => p.mid))} className="p50" />
        {baselines.map((b) => <circle key={b.forecaster} cx={x(end)} cy={y(b.p50!)} r="3" className="baseline-point"><title>{b.forecaster} P50 {px(b.p50)}</title></circle>)}
        {actual != null && Number.isFinite(actual) && <circle cx={x(end)} cy={y(actual)} r="5" className="actual"><title>Evaluated price {px(actual)}</title></circle>}
        <text x={left} y="240" className="lbl">Forecast start</text>
        <text x="716" y="240" className="lbl" textAnchor="end">Step {end}</text>
      </svg>
      <figcaption className="chart-key">
        <span><i className="key-band" /> P10–P90 range</span>
        <span><i className="key-line" /> Median (P50)</span>
        {baselines.length > 0 && <span><i className="key-point" /> Baseline medians at horizon</span>}
        {actual != null && <span><i className="key-actual" /> Evaluated price</span>}
      </figcaption>
    </figure>
  );
}
