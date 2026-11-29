import { Link } from "react-router-dom";
import { FanChart } from "../../ui/components";
import { px, share, signed } from "../../lib/format";
import { direction, label, type SavedReport } from "../../lib/report";
import { useWorkspace } from "../../lib/workspace";
import { PriceChange } from "../../ui/PriceChange";
import { analystFinding } from "./AnalystReports";

export function VerdictContext({ report }: { report: SavedReport }) {
  const v = report.verdict;
  return v ? <>
    {v.headline && <h3 className="committee-headline">{v.headline}</h3>}
    {v.summary && <p className="workspace-prose">{v.summary}</p>}
    {v.thesis && <div className="thesis-summary"><h4>Investment thesis</h4><p className="workspace-prose">{v.thesis}</p></div>}
  </> : <p className="dim">No committee verdict was saved.</p>;
}

function Positions({ report }: { report: SavedReport }) {
  const { agents, expected } = report;
  const received = agents.filter(({ id, report: r }) => r && !r.error && (!expected || expected.includes(id))).length;
  return <section className="workspace-panel positions" aria-label="Analyst disagreement">
    <div className="panel-heading"><h2>Analyst positions</h2><span className="dim">{expected ? `${received}/${expected.length} available` : `${received} available`}</span></div>
    {!agents.length ? <p className="dim">No analyst reports were saved.</p> : <>
      <div className="score-axis" aria-hidden="true"><span>Bearish</span><span>Neutral</span><span>Bullish</span></div>
      <ul className="position-list">{agents.map(({ id, report: r }) => {
        const score = !r?.error && typeof r?.score === "number" && Number.isFinite(r.score) ? r.score : null;
        const status = r?.error ? "Failed" : !r ? "Missing" : score == null ? "Unavailable" : signed(score);
        const length = score == null ? 0 : Math.min(1, Math.abs(score)) * 50;
        return <li key={id}>
          <Link to={`?view=analysts&analyst=${encodeURIComponent(id)}`}>{label(id)}</Link>
          <span className="score-track" aria-hidden="true">{score != null && score !== 0 && <i className={score > 0 ? "positive" : "negative"} style={{ left: `${score > 0 ? 50 : 50 - length}%`, width: `${length}%` }} />}</span>
          <span className={r?.error ? "negative" : score != null && score > 0 ? "positive" : score != null && score < 0 ? "negative" : "dim"}>{status}</span>
        </li>;
      })}</ul>
      {report.scores?.s_final != null && <div className="position-result"><span>Judged direction</span><strong>{direction(report.scores.s_final)} · {signed(report.scores.s_final)}</strong></div>}
    </>}
  </section>;
}

export default function ReportOverview({ report: d }: { report: SavedReport }) {
  const research = useWorkspace().mode === "research";
  const primary = d.forecasts.find((f) => f.is_primary);
  const input = primary?.price_now ?? d.price?.price_now;
  const confidence = d.verdict?.final_confidence ?? d.scores?.confidence;
  const v = d.verdict;
  const findings = d.agents.flatMap(({ id, report }) => {
    const point = !report?.error && report?.key_points?.find((text) => text.trim());
    return point ? [{ id, finding: analystFinding(point, d.run.tags.includes("mock")) }] : [];
  });
  return <div className="workspace-view" id="overview">
    <dl className="metric-ribbon overview-metrics" aria-label="Forecast and confidence summary">
      <div><dt>Recorded input price</dt><dd>{px(input)}</dd><small>Saved run input</small></div>
      <div><dt>Median forecast{research ? "" : " · P50"}</dt><dd>{px(primary?.p50)}</dd><small><PriceChange price={primary?.p50} input={input} /> vs input</small></div>
      <div><dt>Probability of an up move</dt><dd>{share(primary?.prob_up, 1)}</dd><small>Forecast estimate</small></div>
      {research && <div><dt>Model-reported confidence</dt><dd>{share(confidence)}</dd><small>Committee self-assessment</small></div>}
      <div><dt>Forecast range · P10–P90</dt><dd>{primary?.p10 != null && primary.p90 != null ? `${px(primary.p10)} – ${px(primary.p90)}` : "—"}</dd><small>Middle 80% of the model distribution</small></div>
    </dl>
    <div className={`workspace-grid overview-grid${research ? "" : " report-summary-grid"}`}>
      <section className="workspace-panel report-summary"><h2>{research ? "Committee view" : "Executive summary"}</h2><VerdictContext report={d} />
        {!research && <div className="report-summary-links"><Link to="?view=evidence">Sources and evidence</Link><small>{d.snapshots.length} saved {d.snapshots.length === 1 ? "snapshot" : "snapshots"}</small></div>}
      </section>
      {research ? <Positions report={d} /> : <section className="workspace-panel overview-forecast">
        <div className="panel-heading"><h2>Forecast distribution</h2><Link to="?view=forecast">Forecast details</Link></div>
        <FanChart forecasts={d.forecasts} actual={primary?.evaluation?.actual_price} />
        <p className="dim">The shaded range represents the middle 80% of simulated outcomes. Prices can fall outside it.</p>
      </section>}
    </div>
    {!research && <div className="workspace-grid overview-grid">
      <section className="workspace-panel"><h2>Key findings</h2>
        {findings.length ? <ul className="report-list">{findings.map(({ id, finding }) => <li key={id}>
          <Link to={`?view=analysts&analyst=${encodeURIComponent(id)}`}>{label(id)}</Link> · {finding.label
            ? <>{finding.label} <strong>{finding.display}</strong></> : finding.text}</li>)}</ul> :
          <p className="dim">No analyst findings were saved.</p>}
      </section>
      <section className="workspace-panel report-cases">
        <h2>Bull and bear cases</h2>
        {(["bull", "bear"] as const).map((side) => {
          const argument = d.debate.find((turn) => turn.side === side && turn.argument)?.argument;
          return <details key={side}><summary>{side === "bull" ? "Bull case · what could support a rise" : "Bear case · what could pressure the price"}</summary>
            <p className="workspace-prose">{argument ?? "No argument was saved for this side."}</p></details>;
        })}
        {d.debate.length > 0 && <Link to="?view=debate">Read the full debate</Link>}
        <details><summary>Model-reported confidence</summary>
          <p>{share(confidence)} · The committee’s self-assessment. The probability of an up move comes from the forecast distribution.</p>
        </details>
      </section>
    </div>}
    <div className="workspace-grid brief-grid">
      <section className="workspace-panel"><h2>Key risks</h2>{v?.key_risks?.length ? <ul>{v.key_risks.map((risk, i) => <li key={i}>{risk}</li>)}</ul> : <p className="dim">No risks were saved.</p>}</section>
      <section className="workspace-panel"><h2>Invalidation</h2><p>{v?.invalidation || <span className="dim">No invalidation condition was saved.</span>}</p></section>
      <section className="workspace-panel"><h2>Catalysts</h2>{v?.catalysts?.length ? <ul className="catalysts">{v.catalysts.map((c, i) => <li key={i}><time>{c.date}</time><span>{c.event}{c.impact && <small>{label(c.impact)} impact</small>}</span></li>)}</ul> : <p className="dim">No catalysts were saved.</p>}</section>
    </div>
    {!!d.run.degraded?.length && <div className="workspace-notice"><strong>Data quality</strong> {d.run.degraded.map(label).join(" · ")}</div>}
    {d.volatilityFallback && <div className="workspace-notice"><strong>Data quality · Volatility fallback</strong> The forecast uses per-bar volatility because a horizon-scale estimate was unavailable. <Link to="?view=forecast">See forecast inputs</Link></div>}
    {d.errors.length > 0 && <div className="workspace-notice">Some analysis stages reported errors. <Link to="?view=advanced">Open advanced details</Link></div>}
  </div>;
}
