import { useState } from "react";
import { Link } from "react-router-dom";
import { FanChart, Prov } from "../../ui/components";
import { req } from "../../lib/api";
import { dt, httpUrl, num, px, share } from "../../lib/format";
import { label, type SavedReport } from "../../lib/report";
import { PriceChange } from "../../ui/PriceChange";

interface History {
  interval: string;
  candles: { time: number; close: number }[];
  error?: string;
  provenance?: { as_of?: string; url?: string } | null;
}

function SupplementalHistory({ ticker, interval }: { ticker: string; interval: string }) {
  const [data, setData] = useState<History>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const load = async () => {
    setBusy(true);
    setError(undefined);
    try {
      setData(await req<History>(`/history/${encodeURIComponent(ticker)}?interval=${encodeURIComponent(interval)}&limit=120`));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const series = data?.candles.filter(({ time, close }) => Number.isFinite(time) && Number.isFinite(close)) ?? [];
  const closes = series.map(({ close }) => close);
  const lo = Math.min(...closes), hi = Math.max(...closes);
  const path = series.map(({ close }, i) => `${i ? "L" : "M"}${18 + i * 700 / Math.max(1, series.length - 1)},${110 - (close - lo) * 96 / Math.max(hi - lo, 0.001)}`).join(" ");
  const url = httpUrl(data?.provenance?.url);
  return <div className="supplemental">
    <p className="dim">Adjusted closes fetched separately from this run. The series may include later observations or revisions.</p>
    <button disabled={busy} onClick={load}>{busy ? "Loading market history…" : data ? "Reload market history" : "Load market history"}</button>
    {error && <p role="alert" className="error">{error}</p>}
    {data && (series.length ? <figure className="chart">
      {series.length > 1 && <svg viewBox="0 0 736 126" role="img" aria-label="Supplemental adjusted market closes"><path d={path} className="hist" /></svg>}
      <figcaption>{data.interval} closes · {dt(new Date(series[0].time * 1000).toISOString())} to {dt(data.provenance?.as_of ?? new Date(series.at(-1)!.time * 1000).toISOString())} · Latest close {px(series.at(-1)?.close)}{url && <> · <a href={url} target="_blank" rel="noreferrer">Source history</a></>}</figcaption>
    </figure> : <p role="status" className="dim">{data.error || "No market history was returned."}</p>)}
  </div>;
}

export default function ReportForecast({ report: d }: { report: SavedReport }) {
  const primary = d.forecasts.find((f) => f.is_primary);
  const snap = d.priceSnapshot;
  const snapshotIds = new Set(d.snapshots.map(({ id }) => id));
  const monteCarlo = primary?.forecaster === "monte_carlo_gbm";
  const lambda = primary?.provenance.params?.lambda;
  return <section className="workspace-view forecast-view" id="forecast" aria-labelledby="forecast-label">
    <h2 className="view-heading" id="forecast-label">Forecast and baselines</h2>
    {primary ? <>
      <dl className="metric-ribbon forecast-metrics">
        <div><dt>Recorded input price</dt><dd>{px(primary.price_now)}</dd></div>
        {([["P10 · lower quantile", primary.p10], ["P50 · median forecast", primary.p50], ["P90 · upper quantile", primary.p90]] as const).map(([title, value]) =>
          <div key={title}><dt>{title}</dt><dd>{px(value)}</dd><small><PriceChange price={value} input={primary.price_now} /> vs input</small></div>,
        )}
        <div><dt>Estimated P(up)</dt><dd>{share(primary.prob_up, 1)}</dd><small>Chance of finishing above input</small></div>
      </dl>
      <div className="workspace-grid forecast-grid">
        <div className="workspace-panel forecast-plot"><h3>Saved forecast distribution</h3><FanChart forecasts={d.forecasts} actual={primary.evaluation?.actual_price} /></div>
        <aside className="workspace-panel forecast-context">
          <h3>Reading the forecast</h3><p>P10–P90 contains the middle 80% of the model distribution. P50 is the median. Percent changes compare each price quantile with the recorded input price.</p>
          <p className="dim">Forecast calibration has not been validated.</p>
          {d.volatilityFallback && <p className="workspace-notice"><strong>Volatility fallback.</strong> Used {d.price?.sigma_source?.replace(" (horizon-scale fallback)", "")} because a horizon-scale estimate was unavailable.</p>}
          <dl className="evidence-facts">
            <div><dt>Input observation</dt><dd>{snap?.as_of ? dt(snap.as_of) : "Unavailable"}</dd></div>
            <div><dt>Input fetched</dt><dd>{snap?.fetched_at ? dt(snap.fetched_at) : "Unavailable"}</dd></div>
            <div><dt>Forecast target</dt><dd>{dt(d.run.target_time)}</dd></div>
            <div><dt>Volatility per step</dt><dd>{primary.sigma_per_step == null ? "Unavailable" : share(primary.sigma_per_step, 2)}{primary.step_label && ` · ${primary.step_label} bars`}</dd></div>
          </dl>
          {snap && <p><Link to={`?view=evidence&snapshot=${snap.id}`}>Open saved price evidence</Link></p>}
          {monteCarlo && <details className="diagnostic"><summary>Model assumptions</summary><p>Monte Carlo simulates returns from estimated volatility and the judged directional score{typeof lambda === "number" ? ` (tilt scale ${lambda})` : ""}.{d.price?.sigma_source ? ` Volatility input from ${d.price.sigma_source}.` : ""}</p></details>}
        </aside>
      </div>
    </> : <p className="dim">No primary forecast was saved.</p>}
    <div className="workspace-panel baseline-panel">
    <h3>Baseline comparison</h3>
    {d.forecasts.length > 0 && <div className="table-scroll" role="region" aria-label="Forecast comparison" tabIndex={0}>
      <table className="report-table forecast-table">
        <thead><tr><th>Forecaster</th><th className="r">P10</th><th className="r">P50</th><th className="r">P90</th><th className="r">Median change</th><th className="r">P(up)</th><th className="r">Actual</th><th>Direction hit</th><th>Within range</th><th className="r">Brier</th></tr></thead>
        <tbody>{d.forecasts.map((f) => {
          const e = f.evaluation;
          return <tr key={f.id} className={f.is_primary ? "primary" : ""}>
            <th scope="row">{label(f.forecaster)}{f.is_primary && <small>Primary</small>}</th>
            <td className="r"><Prov p={f.provenance} snapshotIds={snapshotIds}>{px(f.p10)}</Prov></td><td className="r"><Prov p={f.provenance} snapshotIds={snapshotIds}>{px(f.p50)}</Prov></td>
            <td className="r"><Prov p={f.provenance} snapshotIds={snapshotIds}>{px(f.p90)}</Prov></td>
            <td className="r"><PriceChange price={f.p50} input={f.price_now} /></td><td className="r"><Prov p={f.provenance} snapshotIds={snapshotIds}>{share(f.prob_up, 1)}</Prov></td>
            <td className="r">{e ? <Prov p={e.provenance}>{px(e.actual_price)}</Prov> : "—"}</td>
            <td>{e?.hit == null ? "—" : e.hit ? "Yes" : "No"}</td><td>{e?.in_band == null ? "—" : e.in_band ? "Yes" : "No"}</td><td className="r">{num(e?.brier)}</td>
          </tr>;
        })}</tbody>
      </table>
    </div>}
    {primary?.evaluation ? <p className="dim">Outcome evaluated {dt(primary.evaluation.evaluated_at)}. The exact outcome bar was not saved.</p>
      : primary && <p className="dim">No evaluated outcome is recorded.{d.run.tags.includes("mock") && " Mock forecasts are not evaluated."}</p>}
    </div>
    <details className="workspace-panel feature-panel"><summary>Supplemental market history</summary>
      <SupplementalHistory ticker={d.run.ticker} interval={primary?.step_label ?? "1d"} /></details>
  </section>;
}
