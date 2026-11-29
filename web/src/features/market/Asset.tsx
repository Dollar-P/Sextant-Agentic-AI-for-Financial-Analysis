import { useEffect, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { Loading } from "../../ui/components";
import { useApi } from "../../lib/api";
import { dt, httpUrl, num, px } from "../../lib/format";
import { assetPath, marketMode, sourceName, type Category, type CategoryData, type Instrument, type Metric, type PriceHistory, type SearchResults, type Source } from "../../lib/market";
import { label, savedReport, type RunResponse } from "../../lib/report";
import MarketChart from "./MarketChart";
import WorkspaceData from "./WorkspaceData";
import { financialValue } from "../../ui/FinancialData";
import { PriceChange } from "../../ui/PriceChange";
import AnalysisLaunch from "../analysis/AnalysisLaunch";
import { jobStatus, type Job } from "../../lib/analysis";
import { useWorkspace } from "../../lib/workspace";
import { WatchButton } from "../../ui/WatchButton";

const views = [["overview", "Overview"], ["technical", "Technicals"], ["fundamentals", "Fundamentals"], ["macro", "Macro"], ["news", "News"]] as const;
const windows = [["1M", "1mo"], ["3M", "3mo"], ["6M", "6mo"], ["1Y", "1y"]] as const;

function observation(value: string | null): string {
  return value ? value.length === 10 ? value : dt(value) : "Unavailable";
}

function SourceLink({ source }: { source: Source }) {
  const url = httpUrl(source.url);
  return url ? <a href={url} target="_blank" rel="noreferrer">{sourceName(source.source_id)}</a> : <span>{sourceName(source.source_id)}</span>;
}

function MarketPrices({ symbol }: { symbol: string }) {
  const [range, setRange] = useState<(typeof windows)[number]>(windows[1]);
  const result = useApi<PriceHistory>(`/history/${encodeURIComponent(symbol)}?interval=1d&period=${range[1]}&limit=300`);
  const history = result.data;
  const candles = history?.candles ?? [];
  const bar = candles.at(-1), preceding = candles.at(-2);
  const source = history?.provenance;
  return <section className="workspace-panel market-panel" aria-label="Market overview">
    <div className="panel-heading market-heading"><div><h2>Price and volume</h2><p className="dim">Adjusted daily bars{history && ` · ${marketMode(history.data_mode)}`}</p></div>
      <div className="range-controls" role="group" aria-label="Price range">
        {windows.map((item) => <button key={item[0]} type="button" aria-pressed={item === range} onClick={() => setRange(item)}>{item[0]}</button>)}
      </div>
    </div>
    {bar && <dl className="market-metrics">
      <div><dt>Latest close{history?.currency && ` (${history.currency})`}</dt><dd>{px(bar.close)}</dd></div>
      <div><dt>Change vs previous close</dt><dd><PriceChange price={bar.close} input={preceding?.close} /></dd></div>
      <div><dt>Session low–high</dt><dd>{px(bar.low)} – {px(bar.high)}</dd></div>
      <div><dt>Session volume</dt><dd>{num(bar.volume, 0)}</dd></div>
    </dl>}
    <Loading loading={result.loading} error={result.error} retry={result.reload} />
    {history && (bar ? <>
      <MarketChart key={range[0]} candles={candles} />
      <div className="market-attribution">
        {source && <span><SourceLink source={source} /></span>}
        <span>Latest bar time {observation(source?.observed_at ?? null)}{source?.observed_at && ` (${Intl.DateTimeFormat().resolvedOptions().timeZone})`}</span>
        <span>{candles.length} bars · {history.interval}{history.interval !== history.requested_interval && ` (requested ${history.requested_interval})`}</span>
      </div>
      {source && <details className="diagnostic"><summary>Data timing and coverage</summary>
        <p>Delivered {observation(source.served_at)}. Upstream fetch time {observation(source.fetched_at)}.</p>
        <p>Exchange {history.exchange ?? "unverified"} · Currency {history.currency ?? "unverified"}. Daily timestamps identify bars and can differ from exchange closing times.</p>
      </details>}
    </> : <p className="workspace-notice" role="status">{history.error ?? "No price bars are available for this range."}</p>)}
  </section>;
}

interface RunRow { run_id: string; tags: string[]; models: Record<string, string> }

function RecentResearch({ symbol }: { symbol: string }) {
  const history = useApi<{ runs: RunRow[] }>(`/runs?ticker=${encodeURIComponent(symbol)}`);
  const runs = history.data?.runs;
  const recent = runs?.find((run) => !run.tags.includes("mock") && !run.tags.includes("legacy") &&
    Object.values(run.models).some((id) => id && id !== "mock")) ?? runs?.[0];
  const detail = useApi<RunResponse>(recent ? `/runs/${encodeURIComponent(recent.run_id)}` : null);
  const report = detail.data && savedReport(detail.data);
  return <section className="workspace-panel recent-research" aria-label="Saved research">
    <div className="panel-heading"><h2>Latest saved research</h2><Link to={`/runs?ticker=${encodeURIComponent(symbol)}`}>All {symbol} research</Link></div>
    {report && <>
      <p className="dim">{[`${label(report.run.mode)} · ${report.run.horizon}`, dt(report.run.created_at), report.provider && label(report.provider),
        report.run.tags.includes("legacy") && "Imported", report.run.tags.includes("smoke") && "Smoke test"].filter(Boolean).join(" · ")}</p>
      {report.verdict?.headline && <h3>{report.verdict.headline}</h3>}
      {report.verdict?.summary && <p className="workspace-prose">{report.verdict.summary}</p>}
      {!report.verdict?.headline && !report.verdict?.summary && <p className="dim">This report has no saved committee summary.</p>}
    </>}
    {recent && <Link to={`/run/${encodeURIComponent(recent.run_id)}`}>Open saved report</Link>}
    {runs && !recent && <p className="dim">No saved research for {symbol}.</p>}
    <Loading loading={history.loading || detail.loading} error={history.error ?? detail.error} />
  </section>;
}

function AnalysisActivity({ symbol }: { symbol: string }) {
  const activity = useApi<{ jobs: Job[] }>(`/analysis/jobs?ticker=${encodeURIComponent(symbol)}&limit=5`);
  if (!activity.data?.jobs.length && !activity.error) return null;
  return <section className="workspace-panel analysis-activity" aria-label="Analysis activity">
    <h2>Analysis activity</h2>
    <Loading error={activity.error} loading={activity.loading} />
    <ul>{activity.data?.jobs.map((j) => <li key={j.run_id}>
      <Link to={`/analysis/${j.run_id}`}>{jobStatus(j)}</Link>
      <span className="dim">{j.profile_label} · {j.horizon} · {dt(j.created_at)}</span>
    </li>)}</ul>
  </section>;
}

const categoryNotes: Record<Category, string> = {
  technical: "Calculated from available daily bars. Indicators use their own lookback, independent of the chart range.",
  fundamentals: "Supplemental company statistics supplied by Yahoo Finance. SEC reported values appear above when available.",
  macro: "General market context. Observation dates identify each series value. Release times and revisions are unverified.",
  news: "Supplemental Yahoo Finance headlines. Publication times are shown when supplied.",
};

function metricValue(metric: Metric): string {
  const { value, unit, id } = metric;
  if (value == null) return "—";
  if (typeof value === "string") return value;
  if (unit === "price") return px(value);
  const display = id === "market_cap" ? financialValue(value, id) : num(value, 2);
  if (unit === "%" || unit === "×") return `${display}${unit}`;
  return unit && unit !== "index" ? `${display} ${unit === "sd" ? "σ" : unit}` : display;
}

function MetricSections({ metrics }: { metrics: Metric[] }) {
  return <div className="current-metric-grid">{[...new Set(metrics.map((m) => m.group))].map((group) => <section key={group} className="workspace-panel current-group">
    <h3>{group}</h3>
    <dl>{metrics.filter((m) => m.group === group).map((metric) => <div key={metric.id}>
      <dt title={metric.description ?? undefined}>{metric.label}</dt><dd>{metricValue(metric)}
        {metric.signal_label && <small>{label(metric.signal_label)}</small>}</dd>
      {metric.change_1m != null && <small>1-month change {metric.change_1m > 0 ? "+" : ""}{num(metric.change_1m, 2)}{metric.change_unit === "%" ? "%" : metric.change_unit === "pp" ? " pp" : ""}</small>}
      {metric.quality_note && <small className="workspace-notice">{metric.quality_note}</small>}
      <small><SourceLink source={metric.source} /> · {metric.source.observed_at ? observation(metric.source.observed_at) : "Observation time unavailable"}</small>
    </div>)}</dl>
  </section>)}</div>;
}

function CategoryView({ symbol, category, disabled = false }: { symbol: string; category: Category; disabled?: boolean }) {
  const { data, loading, error, reload } = useApi<CategoryData>(disabled ? null : `/assets/${encodeURIComponent(symbol)}/data/${category}`);
  if (disabled) return null;
  const title = views.find(([id]) => id === category)?.[1];
  return <section className="workspace-view current-view" aria-label={title}>
    <div className="current-heading"><h2>{title}</h2><p className="dim">{categoryNotes[category]} {data && marketMode(data.data_mode) + "."}</p></div>
    <Loading error={error} loading={loading} retry={reload} />
    {data && <>
      {data.status !== "ok" && <p role="status" className="workspace-notice">{data.status === "partial" ? "Some observations are unavailable." :
        data.issues[0]?.message ?? "No observations are available for this asset."}</p>}
      {category === "news" ? (["issuer", "market_context"] as const).map((relevance) => {
        const articles = data.data.flatMap((item) => "headline" in item && (item.relevance ?? "market_context") === relevance ? [item] : []);
        if (!articles.length) return null;
        return <section key={relevance}><h3>{relevance === "issuer" ? "Issuer coverage" : "Market context"}</h3>
        <ul className="workspace-panel current-news">{articles.map((item, i) => <li key={i}>
          <h3>{httpUrl(item.source.url) ? <a href={httpUrl(item.source.url)!} target="_blank" rel="noreferrer">{item.headline}</a> : item.headline}</h3>
          <span>{item.publisher || "Publisher unavailable"} · {item.source.observed_at ? observation(item.source.observed_at) : "Publication time unavailable"}</span>
        </li>)}</ul></section>;
      }) : <MetricSections metrics={data.data.filter((item): item is Metric => "group" in item)} />}
      {data.data.length > 0 && <details className="workspace-panel feature-panel"><summary>Data timing and coverage</summary>
        <p>Delivered {observation(data.data[0].source.served_at)}. Upstream fetch and publication times are reported only when supplied.</p>
        {data.issues.length > 0 && <ul>{data.issues.map((issue, i) => <li key={i}>{issue.message}</li>)}</ul>}
      </details>}
    </>}
  </section>;
}

export default function Asset() {
  const { ticker = "" } = useParams();
  const { state } = useLocation();
  const [query] = useSearchParams();
  const lookup = useApi<SearchResults>(`/tickers/search?remote=false&q=${encodeURIComponent(ticker)}`);
  const symbol = lookup.data?.normalized_query ?? ticker.trim().toUpperCase();
  const { trackAsset } = useWorkspace();
  const instrument = lookup.data?.results.find((r) => r.symbol === symbol) ??
    ((state as { instrument?: Instrument } | null)?.instrument?.symbol === symbol ? (state as { instrument: Instrument }).instrument : undefined);
  const viewed = lookup.data?.normalized_query ?? instrument?.symbol;
  useEffect(() => {
    if (viewed) trackAsset(viewed);
  }, [viewed, trackAsset]);
  const active = views.find(([id]) => query.get("view") === id)?.[0] ?? "overview";
  return <article className="research-workspace asset-workspace">
    <div className="workspace-chrome">
      <div className="asset-context"><div className="asset-title"><h1>{symbol} {instrument && <span>{instrument.name}</span>}</h1>
        <div className="asset-meta">
          <span>{instrument ? label(instrument.asset_type) : "Unverified instrument"}</span>
          {instrument?.exchange && <span>{instrument.exchange}</span>}{instrument?.currency && <span>{instrument.currency}</span>}
          {lookup.data && <span>Current market data · {marketMode(lookup.data.data_mode)}</span>}
        </div></div>
        <div className="workspace-actions"><WatchButton symbol={symbol} /><Link to={`/runs?ticker=${encodeURIComponent(symbol)}`}>Research history</Link>
          <AnalysisLaunch key={symbol} symbol={symbol} /></div>
      </div>
      <nav className="workspace-tabs" aria-label="Asset views">
        {views.map(([id, title]) => <Link key={id} to={`${assetPath(symbol)}${id === "overview" ? "" : `?view=${id}`}`} state={instrument ? { instrument } : null}
          aria-current={active === id ? "page" : undefined}>{title}</Link>)}
      </nav>
    </div>
    {active === "overview" ? <div className="workspace-view asset-overview"><MarketPrices key={symbol} symbol={symbol} />
      <aside className="asset-research-aside"><WorkspaceData key={symbol} symbol={symbol} view="overview" /><RecentResearch symbol={symbol} /><AnalysisActivity symbol={symbol} /></aside></div>
      : <WorkspaceData key={`${symbol}:${active}`} symbol={symbol} view={active}
          fallback={(disabled) => <CategoryView symbol={symbol} category={active} disabled={disabled} />} />}
  </article>;
}
