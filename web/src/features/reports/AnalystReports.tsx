import { Link } from "react-router-dom";
import { Raw } from "../../ui/components";
import { httpUrl, px, share, signed, usd } from "../../lib/format";
import { direction, label, type AgentReport, type SavedReport, type SnapshotMeta } from "../../lib/report";
import { financialLabel, financialValue, ReadableValue } from "../../ui/FinancialData";

export function TextList({ items }: { items: string[] }) {
  return <ul className="report-list">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>;
}

export function SourceList({ items }: { items: string[] }) {
  return <ul className="report-list sources">{[...new Set(items)].map((item) => {
    const parts = item.split(" | ");
    const href = httpUrl(parts.at(-1));
    const url = href ? new URL(href) : null;
    const article = url?.pathname.split("/").at(-1)?.match(/^([a-z0-9-]+)-\d+\.html$/i)?.[1];
    const name = parts.length > 1 ? parts.slice(0, -1).join(" | ")
      : url ? `${url.hostname}${article ? ` · ${label(article.replaceAll("-", " "))}` : ""}` : label(item);
    return <li key={item}>{href ? <a href={href} title={href} target="_blank" rel="noreferrer">{name}</a> : item.startsWith("get_") ? name : item}</li>;
  })}</ul>;
}

export function analystFinding(item: string, mock: boolean) {
  // The scripted mock emits these structured lines. The reader leaves model prose verbatim.
  const match = mock && item.match(/^[▲▼•] (get_[a-z_]+) ([\w.[\]]+) = ([-+\d,.eE]+)$/u);
  if (!match) return { text: item };
  const [, tool, path, amount] = match;
  const value = Number(amount.replaceAll(",", ""));
  if (!Number.isFinite(value)) return { text: item };
  const fields = path.replace(/^summary\./, "").split(".");
  return {
    text: item, label: fields.map(financialLabel).join(" · "), tool,
    display: financialValue(value, fields.at(-1) ?? ""),
  };
}

function KeyPoints({ items, mock }: { items: string[]; mock: boolean }) {
  const points = items.map((item) => analystFinding(item, mock));
  return <>
    <ul className="finding-list">{points.map((point, i) => <li key={i}>{point.label ? <>
      <span><span>{point.label}</span><small>{label(point.tool!)}</small></span><strong title={point.text}>{point.display}</strong>
    </> : <span>{point.text}</span>}</li>)}</ul>
    {points.some((point) => point.label) && <details className="diagnostic"><summary>Original key points</summary><TextList items={items} /></details>}
  </>;
}

function Scenarios({ probabilities }: { probabilities: NonNullable<AgentReport["scenario_probs"]> }) {
  const options = [["Bull", probabilities.bull, "positive"], ["Base", probabilities.base, "neutral"], ["Bear", probabilities.bear, "negative"]] as const;
  return <div className="scenarios"><h3>Analyst scenarios</h3>
    {options.map(([name, value, tone]) => <div className="scenario-row" key={name}>
      <span>{name}</span><span className="scenario-track" aria-hidden="true"><i className={tone} style={{ width: `${typeof value === "number" && value >= 0 && value <= 1 ? value * 100 : 0}%` }} /></span>
      <strong>{share(value, 1)}</strong>
    </div>)}
  </div>;
}

function PriceLevels({ levels, input }: { levels: NonNullable<AgentReport["key_levels"]>; input: number | null | undefined }) {
  const groups = [["Support", levels.support?.filter(Number.isFinite) ?? [], "positive"],
    ["Resistance", levels.resistance?.filter(Number.isFinite) ?? [], "negative"],
    ["Recorded input", input != null && Number.isFinite(input) ? [input] : [], "neutral"]] as const;
  const values = groups.flatMap(([, prices]) => prices);
  const lo = Math.min(...values), hi = Math.max(...values);
  return <div className="price-levels"><h3>Key price levels</h3>
    {hi > lo && <div className="level-track" aria-hidden="true">
      {groups.map(([name, prices, tone]) => prices.map((value, i) =>
        <i key={`${name}-${i}`} className={tone} title={`${name} ${px(value)}`} style={{ left: `${5 + 90 * (value - lo) / (hi - lo)}%` }} />,
      ))}
    </div>}
    <dl className="levels-values">{groups.filter(([, values]) => values.length).map(([name, values, tone]) =>
      <div key={name}><dt><i className={tone} />{name}</dt><dd>{values.map(px).join(", ")}</dd></div>,
    )}</dl>
  </div>;
}

export function AnalystContent({ r, input, mock }: { r: AgentReport; input?: number | null; mock: boolean }) {
  const risks = [...new Set([...(r.key_risks ?? []), ...(r.risks ?? [])])];
  const levels = r.key_levels;
  return <div className="analyst-content">
    <div className="analyst-prose">
      {r.reasoning && <section><h3>Reasoning</h3><p className="workspace-prose">{r.reasoning}</p></section>}
      {!!r.key_points?.length && <section><h3>Key points</h3><KeyPoints items={r.key_points} mock={mock} /></section>}
      {!!risks.length && <section><h3>Risks</h3><TextList items={risks} /></section>}
      {r.invalidation && <section><h3>Invalidation</h3><p>{r.invalidation}</p></section>}
      {r.extras && Object.keys(r.extras).length > 0 && <section><h3>Additional findings</h3><ReadableValue value={r.extras} /></section>}
    </div>
    <div className="analyst-measures">
      {r.scenario_probs && <Scenarios probabilities={r.scenario_probs} />}
      {levels && (!!levels.support?.length || !!levels.resistance?.length) && <PriceLevels levels={levels} input={input} />}
    </div>
  </div>;
}

function AnalystEvidence({ r, snapshots }: { r: AgentReport; snapshots: SnapshotMeta[] }) {
  const evidence = [...new Set(r.trace?.flatMap(({ snapshot_id }) => snapshot_id != null ? [snapshot_id] : []))];
  return <>
    {!!r.flags?.length && <section><h3>Report flags</h3><TextList items={r.flags.map(label)} /></section>}
    {!!r.sources?.length && <section><h3>Report sources</h3><SourceList items={r.sources} /></section>}
    {evidence.length > 0 && <section><h3>Saved evidence</h3><ul className="inline-list">
      {evidence.map((id) => {
        const snap = snapshots.find((s) => s.id === id);
        return <li key={id}>{snap ? <Link to={`?view=evidence&snapshot=${id}`}>{label(snap.tool)} · #{id}</Link> : `Snapshot #${id} unavailable`}</li>;
      })}
    </ul></section>}
    {(r.model || r.prompt_id || r.agent_version || !!r.trace?.length) && <details className="diagnostic">
      <summary>Model and tool trace</summary>
      <p className="dim">{[r.model, r.agent_version && `Agent ${r.agent_version}`, r.prompt_id, r.cost_usd != null && usd(r.cost_usd)].filter(Boolean).join(" · ")}</p>
      <Raw label="Original tool trace" value={r.trace ?? []} />
    </details>}
  </>;
}

export default function AnalystReports({ report, selected }: { report: SavedReport; selected: string | null }) {
  const current = report.agents.find(({ id }) => id === selected) ?? report.agents.find(({ report }) => report && !report.error) ?? report.agents[0];
  if (!current) return <section className="workspace-view workspace-panel"><h2>Analyst reports</h2><p className="dim">No analyst reports were saved.</p></section>;
  const r = current.report;
  const input = report.price?.price_now ?? report.forecasts.find((f) => f.is_primary)?.price_now;
  return <div className="workspace-view workspace-grid analyst-grid">
    <nav className="workspace-panel analyst-list" aria-label="Select analyst">
      <h2>Analysts</h2>
      {report.agents.map(({ id, report: r }) => <Link key={id} to={`?view=analysts&analyst=${encodeURIComponent(id)}`} aria-current={id === current.id ? "true" : undefined}>
        <span>{label(id)}</span><small className={r?.error ? "negative" : "dim"}>{r?.error ? "Failed" : !r ? "Missing" : direction(r.score)}</small>
      </Link>)}
    </nav>
    <article className="workspace-panel selected-analyst" aria-label={`${label(current.id)} analyst report`}>
      <h2>{label(current.id)}</h2>
      {!r ? <p className="dim">No report was saved for this analyst.</p> : r.error ? <>
        <p className="workspace-notice negative"><strong>Report failed.</strong> {r.error}</p>
        <details className="diagnostic"><summary>Saved partial output</summary>
          <AnalystContent r={r} input={input} mock={report.provider === "mock"} />
          <AnalystEvidence r={r} snapshots={report.snapshots} />
        </details>
      </> : <>
        <dl className="analyst-scoreline"><div><dt>Direction</dt><dd>{direction(r.score)} · {signed(r.score)}</dd></div>
          <div><dt>Model-reported confidence</dt><dd>{share(r.confidence)}</dd></div>
          {r.weight != null && <div><dt>Configured weight</dt><dd>{share(r.weight)}</dd></div>}
        </dl>
        {!r.reasoning && <p className="dim">No reasoning summary was saved.</p>}
        <AnalystContent r={r} input={input} mock={report.provider === "mock"} />
        <AnalystEvidence r={r} snapshots={report.snapshots} />
      </>}
    </article>
  </div>;
}
