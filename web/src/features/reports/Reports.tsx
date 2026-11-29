import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Loading, Tags } from "../../ui/components";
import { horizonLabel } from "../../lib/analysis";
import { useApi } from "../../lib/api";
import { dt, px, share } from "../../lib/format";
import { Icon } from "../../ui/Icon";
import { Empty, PageHeading } from "../../ui/Page";

interface ReportRow {
  run_id: string; ticker: string; created_at: string; horizon: string; tags: string[];
  prob_up: number | null; p50: number | null;
}

export function ReportsFeed({ query, compact = false }: { query: string; compact?: boolean }) {
  const [cursors, setCursors] = useState<string[]>([]);
  const page = cursors.at(-1);
  const params = new URLSearchParams({ limit: compact ? "4" : "30" });
  if (query) params.set("ticker", query);
  if (page) params.set("cursor", page);
  const result = useApi<{ runs: ReportRow[]; next_cursor: string | null }>(`/runs?${params}`);
  return <>
    <Loading loading={result.loading} error={result.error} retry={result.reload} />
    {result.data?.runs.length ? <ul className="product-list">
      {result.data.runs.map((run) => <li key={run.run_id}>
        <Link to={`/run/${encodeURIComponent(run.run_id)}`} className="product-list-link">
          <span className="product-row-icon"><Icon name="report" size={17} /></span>
          <span className="product-row-text"><strong>{run.ticker}</strong><small>{horizonLabel(run.horizon)} forecast · {dt(run.created_at)}</small></span>
          <span className="product-row-forecast"><strong>{px(run.p50)}</strong><small>{run.prob_up == null ? "Median forecast" : `Median · ${share(run.prob_up, 1)} up`}</small></span>
          <Tags tags={run.tags} /><Icon name="chevron" size={14} />
        </Link>
      </li>)}
    </ul> : result.data && <Empty icon="report" title={query ? `No reports for ${query}` : "No reports yet"}>
      <p>{query ? "Clear the ticker filter to see all saved reports." : "Run a demo analysis to create a sample report."}</p>
      {!query && <Link to="/analysis">Start an analysis <Icon name="arrow" size={15} /></Link>}
    </Empty>}
    {!compact && (page || result.data?.next_cursor) && <div className="row product-pagination">
      <button disabled={!page || result.loading} onClick={() => setCursors((prior) => prior.slice(0, -1))}>Previous page</button>
      <button disabled={!result.data?.next_cursor || result.loading}
        onClick={() => { if (result.data?.next_cursor) setCursors((prior) => [...prior, result.data!.next_cursor!]); }}>Next page</button>
    </div>}
  </>;
}

export function Reports() {
  const [params, setParams] = useSearchParams();
  const ticker = params.get("ticker") ?? "";
  const [draft, setDraft] = useState(ticker);
  useEffect(() => setDraft(ticker), [ticker]);
  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const symbol = draft.trim().toUpperCase();
    setParams(symbol ? { ticker: symbol } : {});
  }
  return <article className="product-page">
    <PageHeading title="Reports" text="Find a saved forecast, read its research and inspect the evidence behind it.">
      <Link className="product-secondary" to="/runs">Research history <Icon name="arrow" size={16} /></Link>
    </PageHeading>
    <section className="product-panel" aria-label="Saved reports">
      <form className="report-search" onSubmit={filter}>
        <label>Search by ticker<input name="ticker" type="search" value={draft} onChange={(event) => setDraft(event.target.value)}
          placeholder="e.g. NVDA" maxLength={32} /></label>
        <button type="submit">Search reports</button>{ticker && <button type="button" onClick={() => setParams({})}>Clear filter</button>}
      </form>
      <ReportsFeed key={ticker} query={ticker} />
    </section>
  </article>;
}
