import { useState, type ReactNode } from "react";
import { Loading } from "../../ui/components";
import { useApi } from "../../lib/api";
import { dt, httpUrl, num } from "../../lib/format";
import { marketMode, type Candle } from "../../lib/market";
import { label } from "../../lib/report";
import MarketChart from "./MarketChart";
import "./workspace-data.css";

type View = "overview" | "technical" | "fundamentals" | "macro" | "news";
interface Evidence<T> {
  id: string; field: string; value: T; provider: string; url: string | null; reference: string | null;
  unit: string | null; vintage: string | null; period_end: string | null; observation: string | null;
  published: string | null; fetched: string;
}
interface Statement { statement: string; duration: string; amount: number; taxonomy: string; form: string }
interface Headline { headline: string; publisher: string | null; summary?: string; content: string;
  first_seen?: string; categories?: string[]; entities?: string[]; relevance: string }
interface Bar { start: string; end: string; open: number; high: number; low: number; close: number; volume: number | null }
interface Payload {
  asset: string; data_mode: "live" | "fixture"; served_at: string; market_feeds: string[];
  instrument: { country: string; sector: string; listing: string; shares_per_ads: number; reporting_currency: string; source: string } | null;
  providers: { provider: string; status: string; fetched: string | null; items: number }[];
  data: {
    sentiment?: Record<string, string | number>;
    company_metadata?: Record<string, string | number>; coverage?: Record<string, string[]>; conditions?: Evidence<number>[];
    overlays?: Record<string, (number | null)[]>;
    candles?: Bar[]; feed?: Evidence<never>; identity?: Record<string, string | null>; freshness?: string;
    indicators?: Record<string, { value: number; unit: string }>; benchmark?: { benchmark: string; feed: string; excess_return_pp: number; beta: number | null; correlation: number | null }[];
    statements?: Evidence<Statement>[]; ratios?: { field: string; value: number; unit: string; period_end: string; sources: Evidence<Statement>[] }[];
    filings?: Evidence<{ form: string; items: string[] }>[]; insiders?: Evidence<{ owner: string; shares: number; code: string }>[];
    asset_metrics?: Record<string, string | number | null>; asset_note?: string; selection?: string;
    catalog?: Record<string, { category: string; unit: string; frequency: string }>;
    observations?: Evidence<number>[]; regime?: { field: string; value: number; from: string; unit: string; ref: string; label?: string }[];
    context?: string; events?: Evidence<Headline>[][];
  };
}

function upstream(url: string | null, text: string) {
  const link = httpUrl(url);
  return link ? <a href={link} target="_blank" rel="noreferrer">{text}</a> : text;
}

function Coverage({ data }: { data: Payload }) {
  return <details className="diagnostic"><summary>Provider coverage and freshness</summary>
    {data.providers.length ? <ul className="source-health">{data.providers.map((provider) => <li key={provider.provider}>
      <strong>{label(provider.provider)}</strong><span>{label(provider.status)} · {provider.items} observations</span>
      {provider.fetched && <small>Retrieved {dt(provider.fetched)}</small>}
    </li>)}</ul> : <p className="dim">No providers were queried for this view.</p>}
  </details>;
}

function Metrics({ values }: { values: Record<string, unknown> }) {
  return <dl className="workspace-data-metrics">{Object.entries(values).map(([key, value]) => <div key={key}>
    <dt>{label(key)}</dt><dd>{typeof value === "number" ? num(value, Math.abs(value) > 1000 ? 0 : 2) : String(value ?? "Unavailable")}</dd>
  </div>)}</dl>;
}

function SeriesChart({ values, title, unit }: { values: { date: string; value: number }[]; title: string; unit?: string | null }) {
  const [at, setAt] = useState<number | null>(null);
  if (!values.length) return null;
  const selected = values[Math.min(at ?? values.length - 1, values.length - 1)];
  const lo = Math.min(...values.map((v) => v.value)), hi = Math.max(...values.map((v) => v.value));
  const x = (i: number) => 34 + (values.length > 1 ? i / (values.length - 1) : .5) * 632;
  const y = (n: number) => 164 - (n - lo) / (hi - lo || 1) * 138;
  return <figure className="workspace-series">
    <figcaption><strong>{title}</strong><span>{selected.date} · {num(selected.value, 2)}{unit ? ` ${unit}` : ""}</span></figcaption>
    <svg viewBox="0 0 700 190" role="img" aria-label={title}>
      {[26, 95, 164].map((n) => <line key={n} className="chart-gridline" x1="34" x2="666" y1={n} y2={n} />)}
      <polyline className="workspace-series-line" fill="none" points={values.map((v, i) => `${x(i)},${y(v.value)}`).join(" ")} />
      <circle className="workspace-series-point" cx={x(values.indexOf(selected))} cy={y(selected.value)} r="5" />
      <text x="34" y="185">{values[0].date}</text><text x="666" y="185" textAnchor="end">{values.at(-1)?.date}</text>
    </svg>
    {values.length > 1 && <label className="chart-scrubber">Inspect observation <input type="range" min={0} max={values.length - 1}
      value={values.indexOf(selected)} aria-valuetext={selected.date} onChange={(event) => setAt(event.target.valueAsNumber)} /></label>}
  </figure>;
}

function Technical({ data }: { data: Payload["data"] }) {
  const [range, setRange] = useState(64);
  const [overlay, setOverlay] = useState("none");
  const bars = data.candles ?? [];
  const candles: Candle[] = bars.map((row) => ({ ...row, time: Date.parse(row.start) / 1000 }));
  const averaged = Object.fromEntries(Object.entries(data.overlays ?? {}).filter(([name]) =>
    overlay === "Bollinger" ? name.startsWith("Bollinger ") : name === overlay).map(([name, values]) => [name, values.slice(-range)]));
  return <>
    {!!candles.length && <>
      <div className="workspace-data-controls">
        <label>Displayed bars <select value={range} onChange={(event) => setRange(Number(event.target.value))}>
          <option value={22}>22 sessions</option><option value={64}>64 sessions</option><option value={300}>All loaded</option>
        </select></label>
        <label>Indicator overlay <select value={overlay} onChange={(event) => setOverlay(event.target.value)}>
          <option value="none">None</option>{["SMA 20", "SMA 50", "SMA 200", "EMA 12", "EMA 26", "Bollinger"].map((name) => <option key={name}>{name}</option>)}
        </select></label>
      </div>
      <p className="dim">{Object.values(data.identity ?? {}).filter(Boolean).join(" · ")} · latest close {dt(bars.at(-1)?.end)}</p>
      {data.freshness === "stale" && <p className="workspace-notice">The latest completed bar is more than seven calendar days old.</p>}
      <MarketChart candles={candles.slice(-range)} overlays={averaged} />
      <Metrics values={Object.fromEntries(Object.entries(data.indicators ?? {}).map(([name, m]) =>
        [name, `${num(m.value, 3)} ${m.unit}`]))} />
      {data.benchmark?.map((row) => <section key={row.benchmark}><h3>Benchmark · {row.benchmark}</h3>
        <p className="dim">20 matched sessions · {label(row.feed)}</p>
        <Metrics values={{ excess_return_pp: row.excess_return_pp, beta: row.beta, correlation: row.correlation }} /></section>)}
    </>}
  </>;
}

function Statements({ data }: { data: Payload["data"] }) {
  const [period, setPeriod] = useState("annual");
  const [statement, setStatement] = useState("income");
  const [metric, setMetric] = useState("revenue");
  const rows = (data.statements ?? []).filter((r) => r.value.statement === statement &&
    (statement === "balance" ? r.value.duration === "instant" : r.value.duration === period));
  const periods = [...new Set(rows.map((r) => r.period_end))].sort().reverse().slice(0, 5);
  const fields = [...new Set(rows.map((r) => r.field))];
  const trend = rows.filter((r) => r.field === (fields.includes(metric) ? metric : fields[0])).sort((a, b) => (a.period_end ?? "").localeCompare(b.period_end ?? ""));
  const last = trend.at(-1);
  const compatible = last ? trend.filter((r) => r.unit === last.unit && r.value.taxonomy === last.value.taxonomy) : [];
  return <>
    {data.asset_note && <p className="dim">{data.asset_note}</p>}
    {data.asset_metrics && <><h3>Crypto asset evidence</h3><Metrics values={data.asset_metrics} /></>}
    {!!data.statements?.length && <>
      <div className="workspace-data-controls">
        <label>Statement <select value={statement} onChange={(e) => setStatement(e.target.value)}>
          <option value="income">Income statement</option><option value="balance">Balance sheet</option><option value="cash_flow">Cash flow</option>
        </select></label>
        {statement !== "balance" && <label>Period <select value={period} onChange={(e) => setPeriod(e.target.value)}>
          <option value="annual">Annual</option><option value="quarter">Quarterly</option>
        </select></label>}
        {!!fields.length && <label>Chart metric <select value={fields.includes(metric) ? metric : fields[0]} onChange={(e) => setMetric(e.target.value)}>
          {fields.map((field) => <option key={field} value={field}>{label(field)}</option>)}
        </select></label>}
      </div>
      {last && <SeriesChart key={last.field} title={label(last.field)} unit={last.unit}
        values={compatible.map((row) => ({ date: row.period_end ?? "", value: row.value.amount }))} />}
      {periods.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Reported financial statements">
        <table className="report-table"><thead><tr><th>Reported line item</th>{periods.map((period) => <th key={period}>{period}</th>)}</tr></thead>
          <tbody>{fields.map((field) => <tr key={field}><th scope="row">{label(field)}</th>{periods.map((period) =>
            <td key={period}>{rows.filter((row) => row.field === field && row.period_end === period).map((row) =>
              <div key={row.id}>{upstream(row.url, `${num(row.value.amount, 2)} ${row.unit ?? ""}`)}
                <small> · {row.value.form} · {row.value.taxonomy}</small></div>)}</td>)}</tr>)}</tbody>
        </table></div> : <p className="workspace-notice">This statement and period have no compatible reported facts.</p>}
    </>}
    {!!data.ratios?.length && <><h3>Calculated metrics</h3><Metrics values={Object.fromEntries(data.ratios.map((r) =>
      [r.field, `${num(r.value, 2)} ${r.unit} · ${r.period_end}`]))} /></>}
    {!!data.filings?.length && <><h3>Recent filings</h3><ul className="source-health">{data.filings.map((filing) => <li key={filing.id}>
      {upstream(filing.url, filing.value.form)} · <span>{filing.reference}</span> · <small>{dt(filing.published)}</small></li>)}</ul></>}
    {!!data.insiders?.length && <><h3>Reported ownership transactions</h3><ul>{data.insiders.map((r) => <li key={r.id}>
      {upstream(r.url, r.value.owner || "Form 4")} · {num(r.value.shares, 0)} shares · code {r.value.code} · {r.period_end}</li>)}</ul></>}
  </>;
}

function Macro({ data, change }: { data: Payload["data"]; change: (series: string) => void }) {
  const items = data.observations ?? [], latest = items[0];
  const info = data.catalog?.[data.selection ?? ""];
  return <>
    <p className="dim">{data.context}</p>
    <div className="workspace-data-controls"><label>Economic series <select value={data.selection} onChange={(e) => change(e.target.value)}>
      {Object.entries(data.catalog ?? {}).map(([id, series]) => <option value={id} key={id}>{id} · {label(series.category)}</option>)}
    </select></label></div>
    {latest && <>
      <SeriesChart key={data.selection} title={data.selection ?? "Economic observations"} unit={latest.unit}
        values={[...items].reverse().map((row) => ({ date: row.reference ?? "", value: row.value }))} />
      <p className="dim">{upstream(latest.url, label(latest.provider))} · {info?.frequency} · Observed {latest.reference}
        {" · "}{latest.vintage ? `Vintage ${latest.vintage}` : "Current revised series"}
        {" · "}{latest.published ? `Published ${dt(latest.published)}` : "Publication time unavailable"}</p>
    </>}
    {!!data.regime?.length && <Metrics values={Object.fromEntries(data.regime.map((item) =>
      [item.field, `${num(item.value, 2)} ${item.unit} · ${label(item.from)} · ${item.ref}${item.label ? ` · ${label(item.label)}` : ""}`]))} />}
  </>;
}

function Events({ data }: { data: Payload["data"] }) {
  const [source, setSource] = useState("");
  const groups = data.events ?? [];
  const providers = [...new Set(groups.flat().map((item) => item.provider))];
  return <>
    <div className="workspace-data-controls"><label>Filter by source <select value={source} onChange={(e) => setSource(e.target.value)}>
      <option value="">All sources</option>{providers.map((id) => <option value={id} key={id}>{label(id)}</option>)}
    </select></label></div>
    {["issuer", "context"].map((kind) => {
      const rows = groups.filter((group) => group[0].value.relevance === kind && (!source || group.some((r) => r.provider === source)));
      return rows.length > 0 && <section key={kind}><h3>{kind === "issuer" ? "Issuer coverage" : "Market context"}</h3>
        <ul className="current-news">{rows.map((group) => {
          const item = (source ? group.find((row) => row.provider === source) : undefined) ?? group[0];
          return <li key={item.id}><h3>{upstream(item.url, item.value.headline)}</h3>
            <span>{item.value.publisher ?? label(item.provider)} · {item.published ? `Published ${dt(item.published)}` : "Publication time unavailable"}</span>
            <small>{item.value.categories?.map(label).join(" · ")}{item.value.entities?.length ? ` · ${item.value.entities.join(", ")}` : ""}</small>
            <small>Retrieved {dt(item.fetched)}{item.value.first_seen ? ` · First seen ${dt(item.value.first_seen)}` : ""} · {item.value.content === "filing_metadata" ? "Filing metadata" : "Headline evidence"}</small>
            {item.value.summary && <p className="dim">{item.value.summary}</p>}
            {group.length > 1 && <details><summary>{group.length - 1} related copies</summary>
              {group.filter((row) => row.id !== item.id).map((row) => <p key={row.id}>{upstream(row.url, row.value.publisher ?? label(row.provider))}</p>)}</details>}
          </li>;
        })}</ul></section>;
    })}
  </>;
}

export default function WorkspaceData({ symbol, view, fallback }: { symbol: string; view: View; fallback?: (disabled: boolean) => ReactNode }) {
  const [feed, setFeed] = useState("yahoo");
  const [series, setSeries] = useState("");
  const [refresh, setRefresh] = useState(false);
  const rest = useApi<Payload>(`/assets/${encodeURIComponent(symbol)}/workspace/${view}?feed=${feed}${series ? `&series=${series}` : ""}&refresh=${refresh}`);
  const got = rest.data;
  const content = got?.data;
  const hasNews = !!content?.events?.length;
  const title = { overview: "Market and issuer context", technical: "Market structure", fundamentals: "Reported financial evidence",
    macro: "Economic dashboard", news: "News and event timeline" }[view];
  return <>
    <section className="workspace-panel workspace-data-panel" aria-label={title}>
      <header className="panel-heading"><div><h2>{title}</h2>{got && <p className="dim">{marketMode(got.data_mode)} · {dt(got.served_at)}</p>}</div>
        <button type="button" disabled={rest.loading} onClick={() => { if (refresh) rest.reload(); else setRefresh(true); }}>Refresh data</button></header>
      {rest.loading && <div className="workspace-data-skeleton" aria-hidden="true" />}
      <Loading error={rest.error} loading={rest.loading} retry={rest.reload} />
      {got && content && <>
        {got.instrument && ["overview", "fundamentals", "macro"].includes(view) && <p className="workspace-notice">
          {got.instrument.country} · {got.instrument.sector} · {got.instrument.listing} · {got.instrument.shares_per_ads} ordinary shares per ADS.{" "}
          {upstream(got.instrument.source, "20-F issuer profile")}</p>}
        {view === "overview" && <>
          {content.company_metadata && <Metrics values={content.company_metadata} />}
          {content.sentiment && <><h3>Crypto sentiment</h3><Metrics values={content.sentiment} /></>}
          {content.conditions?.map((r) => <p key={r.id}>{upstream(r.url, "Cboe VIX")} · {num(r.value, 2)} · {r.period_end}</p>)}
          {content.coverage && <dl className="workspace-data-metrics">{Object.entries(content.coverage).map(([key, values]) =>
            <div key={key}><dt>{label(key)}</dt><dd>{values.length ? values.map(label).join(", ") : "Unavailable"}</dd></div>)}</dl>}
        </>}
        {view === "technical" && <><div className="workspace-data-controls"><label>Market feed <select value={feed} onChange={(e) => setFeed(e.target.value)}>
          {got.market_feeds.map((name) => <option key={name} value={name}>{name === "alpaca" ? "Alpaca IEX · single venue" : name === "yahoo" ? "Yahoo · canonical research basis" : label(name)}</option>)}
        </select></label></div><Technical data={content} /></>}
        {view === "fundamentals" && <Statements data={content} />}
        {view === "macro" && <Macro data={content} change={setSeries} />}
        {view === "news" && <Events data={content} />}
        {!Object.values(content).some((value) => Array.isArray(value) ? value.length : value) &&
          <p className="workspace-notice">No compatible observations were supplied.</p>}
        <Coverage data={got} />
      </>}
    </section>
    {fallback?.(view === "news" && hasNews)}
  </>;
}
