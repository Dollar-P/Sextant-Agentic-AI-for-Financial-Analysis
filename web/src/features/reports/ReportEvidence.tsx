import { Link } from "react-router-dom";
import { Loading, Raw } from "../../ui/components";
import { useApi } from "../../lib/api";
import { dt, httpUrl } from "../../lib/format";
import { label, type SavedReport } from "../../lib/report";
import { financialLabel, ReadableValue, SnapshotData } from "../../ui/FinancialData";

export interface SnapshotDetail {
  id: number; run_id: string; tool: string; args_hash: string; source_id: string | null; url: string | null;
  fetched_at: string | null; as_of: string | null; point_in_time: boolean; verified: boolean; payload: unknown;
  used_by: { agents: { agent: string; tool: string; args: unknown }[]; features: string[]; stages: string[] };
}

const groups = [
  ["Market prices", ["price_and_sigma", "get_price_history"]],
  ["Technicals", ["get_indicators", "get_market_structure", "get_relative_strength"]],
  ["Fundamentals", ["get_fundamentals", "get_financial_statements", "get_financial_ratios", "get_company_filings", "get_insider_transactions", "get_valuation_metrics", "get_peer_comparison"]],
  ["Macro and sentiment", ["get_macro", "get_sentiment", "get_onchain_lite", "get_macro_series", "get_macro_regime", "get_yield_curve", "get_credit_conditions"]],
  ["News and documents", ["get_news", "web_search", "fetch_url", "get_event_timeline", "get_company_events"]],
] as const;

function domain(tool: string) {
  return groups.find(([, tools]) => (tools as readonly string[]).includes(tool))?.[0] ?? "Other sources";
}

function sourceName(source: string | null) {
  switch (source) {
    case "yfinance": return "Yahoo Finance";
    case "fred+yfinance": return "FRED and Yahoo Finance";
    case "yfinance+alternative.me": return "Yahoo Finance and Alternative.me";
    default: return source ?? "Source unavailable";
  }
}

interface EvidenceReference {
  id: string; field: string; provider: string; url: string | null; reference: string | null;
  available: string | null; fetched: string | null; vintage: string | null;
  period_end: string | null; observation: string | null; published: string | null;
}

export function SnapshotRecord({ snapshot: s }: { snapshot: SnapshotDetail }) {
  const evidence = (s.payload as { evidence?: EvidenceReference[] } | null)?.evidence;
  const url = httpUrl(s.url);
  const used = [...new Set([
    ...s.used_by.agents.map((a) => label(a.agent)),
    ...s.used_by.stages.map(label),
    ...s.used_by.features.map(financialLabel),
  ])];
  return <>
    <dl className="evidence-facts">
      <div><dt>Source</dt><dd>{url ? <a href={url} title={url} target="_blank" rel="noreferrer">{sourceName(s.source_id)}</a> : sourceName(s.source_id)}{!s.verified && <small> · Unverified</small>}</dd></div>
      <div><dt>Recorded as of</dt><dd>{dt(s.as_of)}</dd></div>
      <div><dt>Fetched</dt><dd>{dt(s.fetched_at)}</dd></div>
    </dl>
    {!!used.length && <p className="evidence-used"><strong>Used by</strong> {used.join(" · ")}</p>}
    <SnapshotData payload={s.payload} />
    {!!evidence?.length && <details className="diagnostic">
      <summary>Evidence references ({evidence.length})</summary>
      <ul className="report-list">{evidence.map((item) => {
        const link = httpUrl(item.url);
        return <li key={item.id}><code>{item.id}</code> · {label(item.field)} · {label(item.provider)}
          {link && <> · <a href={link} target="_blank" rel="noreferrer">Upstream source</a></>}
          {item.period_end && <> · Period end {item.period_end}</>}
          {item.observation && <> · Observed {dt(item.observation)}</>}
          {item.published && <> · Published {dt(item.published)}</>}
          {item.available && item.available !== item.published && <> · Available {dt(item.available)}</>}
          {item.vintage && <> · Vintage {item.vintage}</>}
          {item.fetched && <> · Retrieved {dt(item.fetched)}</>}
        </li>;
      })}</ul>
    </details>}
    <details className="diagnostic"><summary>Provenance and original data</summary>
      <dl className="report-facts">
        <div><dt>Provider identifier</dt><dd>{s.source_id ?? "Unavailable"}</dd></div>
        <div><dt>Tool identifier</dt><dd>{s.tool}</dd></div>
        <div><dt>Point-in-time support</dt><dd>{s.point_in_time ? "Available" : "Unavailable"}</dd></div>
        <div><dt>Arguments hash</dt><dd><code>{s.args_hash}</code></dd></div>
      </dl>
      <Raw label="Original snapshot payload" value={s.payload} />
      <Raw label="Snapshot attribution" value={s.used_by} />
    </details>
  </>;
}

export default function ReportEvidence({ report: d, selected }: { report: SavedReport; selected: string | null }) {
  const current = d.snapshots.find((s) => String(s.id) === selected) ?? d.snapshots[0];
  const s = useApi<SnapshotDetail>(current ? `/snapshots/${current.id}` : null);
  const domains = [...groups.map(([group]) => group), "Other sources"];
  return <section className="workspace-view" aria-label="Data and evidence">
    {d.research_data && <section className="workspace-panel">
      <h2>Research data coverage</h2>
      <p className="dim">{label(d.research_data.profile)} · {d.research_data.shared_context_bytes} bytes of shared evidence</p>
      <ul className="report-list">{Object.entries(d.research_data.domains).map(([key, stats]) => <li key={key}>
        {label(key)} · {stats.shared_items} shared items · {stats.tool_calls} tool calls
        {stats.snapshot && <> · <Link to={`?view=evidence&snapshot=${stats.snapshot}`}>Inspect evidence</Link></>}
        {stats.unavailable && (typeof stats.unavailable === "string" ? <> · {label(stats.unavailable)}</> :
          Object.entries(stats.unavailable).map(([provider, reason]) => <small key={provider}> · {label(provider)} {label(reason)}</small>))}
      </li>)}</ul>
    </section>}
    {d.agents.some((agent) => agent.report?.citations) && <section className="workspace-panel">
      <h2>Citation coverage</h2>
      <p className="dim">An ID resolves when its evidence was visible to that analyst. Claim accuracy requires reviewing the linked evidence.</p>
      <ul className="report-list">{d.agents.flatMap(({ id, report }) => report?.citations ? [
        <li key={id}><strong>{label(id)}</strong> · {report.citations.resolved.length} resolved · {report.citations.unresolved.length} unresolved
          {" · "}{report.citations.uncited_key_points} of {report.citations.key_points} key points lack a resolved ID
          {!!report.citations.unresolved.length && <p>Unresolved IDs {report.citations.unresolved.join(", ")}</p>}
          {!!report.citations.resolved.length && <p>{report.citations.resolved.map((citation) => <span key={citation.id}>
            {citation.snapshot_id ? <Link to={`?view=evidence&snapshot=${citation.snapshot_id}`}>{citation.id}</Link> : citation.id}
            {" · "}{label(citation.via)}{" "}</span>)}</p>}
        </li>,
      ] : [])}</ul>
    </section>}
    {current ? <div className="workspace-grid evidence-grid">
      <nav className="workspace-panel snapshot-list" aria-label="Saved snapshots by domain">
        <h2>Saved snapshots <span className="dim">{d.snapshots.length}</span></h2>
        {domains.map((name) => {
          const items = d.snapshots.filter(({ tool }) => domain(tool) === name);
          const active = name === domain(current.tool);
          return items.length > 0 && <section key={name}>
            <h3><Link className="snapshot-domain" to={`?view=evidence&snapshot=${active ? current.id : items[0].id}`} aria-current={active ? "true" : undefined}>
              <span>{name}</span><small>{items.length}</small>
            </Link></h3>
            {active && items.map((item) => <Link className="snapshot-item" key={item.id} to={`?view=evidence&snapshot=${item.id}`} aria-current={item.id === current.id ? "true" : undefined}>
              <span>{label(item.tool)}</span><small>{sourceName(item.source_id)} · #{item.id}</small>
            </Link>)}
          </section>;
        })}
      </nav>
      <section className="workspace-panel snapshot-reader" aria-label="Selected snapshot">
        <div className="panel-heading"><h2>{label(current.tool)}</h2><Link to={`/snapshot/${current.id}`}>Open snapshot #{current.id}</Link></div>
        <p className="dim evidence-note">Saved with the analysis. Some sources record retrieval time as their data timestamp.</p>
        {s.data ? <SnapshotRecord snapshot={s.data} /> : <Loading loading={s.loading} error={s.error} />}
      </section>
    </div> : <div className="workspace-panel"><h2>Saved snapshots</h2><p className="dim">{d.run.tags.includes("legacy") ? "The imported record does not contain source snapshots." : "No source snapshots were saved."}</p></div>}
    {d.features.length > 0 && <details className="workspace-panel feature-panel">
      <summary>Calculated features ({d.features.length})</summary>
      <div className="table-scroll" role="region" aria-label="Calculated features" tabIndex={0}>
        <table className="report-table"><thead><tr><th>Feature</th><th>Value</th><th>Unit</th><th>Evidence</th></tr></thead>
          <tbody>{d.features.map((f, i) => <tr key={i}>
            <th scope="row" title={f.description ?? undefined}>{financialLabel(f.name)}</th><td><ReadableValue value={f.value} field={f.name} /></td>
            <td>{f.unit ?? "—"}</td><td>{f.snapshot_ids.length ? f.snapshot_ids.map((id) => d.snapshots.some((item) => item.id === id)
              ? <Link key={id} to={`?view=evidence&snapshot=${id}`}>#{id} </Link> : <span key={id}>#{id} unavailable </span>) : "No linked snapshot"}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>}
  </section>;
}
