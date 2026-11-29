import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Loading, Raw } from "../../ui/components";
import { post, useApi } from "../../lib/api";
import { dt, num, signed, usd } from "../../lib/format";
import { assetPath } from "../../lib/market";
import { label, savedReport, type RunResponse, type SavedReport } from "../../lib/report";
import { useRunStream } from "../../lib/useRunStream";
import { useWorkspace } from "../../lib/workspace";
import { analysisPath } from "../../lib/analysis";
import { Icon } from "../../ui/Icon";
import StageTimeline from "../../ui/StageTimeline";
import AnalystReports, { SourceList, TextList } from "./AnalystReports";
import ReportEvidence from "./ReportEvidence";
import ReportForecast from "./ReportForecast";
import ReportOverview, { VerdictContext } from "./ReportOverview";

const VIEWS = [
  ["overview", "Overview"], ["analysts", "Analysts"], ["debate", "Debate"],
  ["forecast", "Forecast"], ["evidence", "Data & Evidence"],
] as const;

function Debate({ report: d }: { report: SavedReport }) {
  const v = d.verdict;
  return <div className="workspace-view workspace-grid debate-grid">
    <section className="workspace-panel" aria-label="Debate">
      <h2>Debate</h2>
      {d.debate.length ? <ol className="debate-timeline">{d.debate.map((turn, i) =>
        <li key={i} className={turn.side === "bull" ? "bull-turn" : turn.side === "bear" ? "bear-turn" : ""}>
          <div className="turn-heading"><h3>{label(turn.side)}</h3>{turn.turn && <span>{label(turn.turn)}</span>}</div>
          {turn.argument && <p className="workspace-prose">{turn.argument}</p>}
          {turn.strongest_opponent_point && <div className="opposing-point"><strong>Strongest opposing point</strong><p>{turn.strongest_opponent_point}</p></div>}
        </li>,
      )}</ol> : <p className="dim">{d.debateApplicable === false ? "Debate was not part of this pipeline." : "No debate was saved."}</p>}
      <section className="saved-news"><h3>Saved news brief</h3>
        {d.news_state && <p className="dim">News Researcher · {label(d.news_state.state)}{d.news_state.reason ? ` · ${label(d.news_state.reason)}` : ""}</p>}
        {d.news && (d.news.bullets?.length || d.news.links?.length) ? <>
          {!!d.news.bullets?.length && <TextList items={d.news.bullets} />}
          {!!d.news.links?.length && <SourceList items={d.news.links} />}
        </> : <p className="dim">No news brief was saved.</p>}
      </section>
    </section>
    <aside className="workspace-panel judgment" aria-label="Judge’s conclusion">
      <h2>Judge’s conclusion</h2>
      <VerdictContext report={d} />
      {v && <dl className="evidence-facts">
        <div><dt>Aggregate score</dt><dd>{signed(d.scores?.s_raw)}</dd></div>
        <div><dt>Judge adjustment</dt><dd>{signed(v.adjustment ?? d.scores?.adjustment)}</dd></div>
        <div><dt>Final score</dt><dd>{signed(d.scores?.s_final)}</dd></div>
      </dl>}
    </aside>
  </div>;
}

function Diagnostics({ report: d, raw }: { report: SavedReport; raw: RunResponse }) {
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const replay = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const r = await post<{ run_id: string }>(`/runs/${encodeURIComponent(d.run.run_id)}/replay`);
      nav(`/run/${r.run_id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return <section className="workspace-view workspace-panel" id="diagnostics" aria-labelledby="diagnostics-label">
    <h2 id="diagnostics-label">Advanced details</h2>
    <details className="diagnostic">
      <summary>Run metadata and model usage</summary>
      <dl className="report-facts">
        <div><dt>Run ID</dt><dd><code>{d.run.run_id}</code></dd></div>
        <div><dt>Experiment</dt><dd>{d.run.experiment_id != null ? <Link to={`/experiments/${d.run.experiment_id}`}>Experiment {d.run.experiment_id}</Link> : "Unavailable"}</dd></div>
        <div><dt>Pipeline</dt><dd>{d.run.pipeline_id ?? "Unavailable"}</dd></div>
        <div><dt>Tracked cost · list price</dt><dd>{usd(d.run.cost_usd)}</dd></div>
        <div><dt>Estimated after local Search allowance</dt><dd>{usd(d.run.cost_actual_usd)}</dd></div>
        <div><dt>Independently billed cost</dt><dd>Unavailable in Sextant</dd></div>
        <div><dt>Elapsed time</dt><dd>{d.run.elapsed_s && d.run.elapsed_s > 0 ? `${num(d.run.elapsed_s, 1)} s` : "Unavailable"}</dd></div>
        <div><dt>Seed</dt><dd>{d.run.seed ?? "—"}</dd></div>
        <div><dt>Configured search path</dt><dd>{d.run.search_mode === "grounded" ? "Provider Search with tools supported" : d.run.search_mode ? label(d.run.search_mode) : "Unavailable"}</dd></div>
        {d.usage?.some((row) => row.search_calls != null) && <div><dt>Tracked Search units</dt>
          <dd>{d.usage.reduce((total, row) => total + (row.search_calls ?? 0), 0)}</dd></div>}
        <div><dt>Entry point</dt><dd>{d.run.source ?? "Unavailable"}</dd></div>
        <div><dt>Aggregator</dt><dd>{d.scores?.aggregator ?? "Unavailable"}</dd></div>
        {d.run.as_of && <div><dt>Historical decision time</dt><dd>{dt(d.run.as_of)}</dd></div>}
        {!!d.run.tags.length && <div><dt>Run tags</dt><dd>{d.run.tags.join(" · ")}</dd></div>}
        {!!d.excluded_from_headline?.length && <div><dt>Excluded from headline statistics</dt><dd>{d.excluded_from_headline.join(" · ")}</dd></div>}
        {Object.entries(d.run.models).map(([role, model]) => model && <div key={role}><dt>{label(role)} model</dt><dd>{model}</dd></div>)}
      </dl>
      {d.telemetry ? <dl className="financial-fields">
        <div><dt>Measured requests</dt><dd>{d.telemetry.measured_requests} · {d.telemetry.probes} probes · {d.telemetry.repairs} repairs</dd></div>
        <div><dt>Combined request time</dt><dd>{num(d.telemetry.request_ms / 1000, 2)} s</dd></div>
        <div><dt>Tokens</dt><dd>{num(d.telemetry.input_tokens, 0)} input · {num(d.telemetry.output_tokens, 0)} output · {num(d.telemetry.thinking_tokens, 0)} reasoning</dd></div>
        <div><dt>Cached input tokens</dt><dd>{d.telemetry.cached_input_tokens == null ? "Provider did not report" :
          `${num(d.telemetry.cached_input_tokens, 0)} reported across ${d.telemetry.cache_reports} measured requests`}</dd></div>
        <div><dt>Native Search enabled</dt><dd>{d.telemetry.search_enabled_requests} requests</dd></div>
        <div><dt>Provider-reported Search queries</dt><dd>{d.telemetry.reported_search_queries}</dd></div>
        <div><dt>Source references returned</dt><dd>{d.telemetry.returned_sources}</dd></div>
      </dl> : <p className="dim">Detailed request telemetry is unavailable for this run.</p>}
      <Raw label="Usage rows (JSON)" value={d.usage ?? []} />
    </details>
    <Raw label="Raw run detail (JSON)" value={raw} />
    <p><button onClick={replay} disabled={busy}>Replay this run</button> <span className="dim">Uses saved data. No model call.</span></p>
    {error && <p className="error" role="alert">{error}</p>}
  </section>;
}

function SavedResearch({ report: d, raw }: { report: SavedReport; raw: RunResponse }) {
  const [query] = useSearchParams();
  const { hash } = useLocation();
  const research = useWorkspace().mode === "research";
  const oldAnalyst = d.agents.find(({ id }) => hash === `#analyst-${encodeURIComponent(id)}`);
  const oldView = oldAnalyst ? "analysts" : hash === "#diagnostics" ? "advanced" : hash.slice(1);
  const requested = query.get("view") ?? oldView;
  const view = requested === "advanced" || VIEWS.some(([id]) => id === requested) ? requested : "overview";
  const workingMode = d.run.tags.includes("mock") ? "Mock analysis" : d.run.tags.includes("legacy") ? "Imported research" : "Saved analysis";
  const history = `/runs?ticker=${encodeURIComponent(d.run.ticker)}`;
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view]);
  return <article className="research-workspace report-workspace">
    <div className="workspace-chrome">
      <div className="asset-context">
        <div className="asset-title"><h1><Link to={assetPath(d.run.ticker)}>{d.run.ticker}</Link> <span>Research report</span></h1>
          <div className="asset-meta"><span>{label(d.run.mode)} · {d.run.horizon}</span><time title={Intl.DateTimeFormat().resolvedOptions().timeZone}>{dt(d.run.created_at)}</time>
            <span>{workingMode}{d.provider && d.provider !== "mock" && ` · ${label(d.provider)}`}</span></div></div>
        <div className="workspace-actions"><a href={`/api/runs/${encodeURIComponent(d.run.run_id)}/export`} download>Export research ZIP</a><Link className="product-secondary" to={analysisPath(d.run.ticker)}><Icon name="analysis" size={15} />New analysis</Link><Link to={history}>{d.run.ticker} history</Link>{research &&
          <Link to="?view=advanced" aria-current={view === "advanced" ? "page" : undefined}>Advanced</Link>}</div>
      </div>
      <nav className="workspace-tabs" aria-label="Research views">
        {VIEWS.filter(([id]) => research || (id !== "analysts" && id !== "debate")).map(([id, title]) =>
          <Link key={id} to={id === "overview" ? "." : `?view=${id}`} aria-current={view === id ? "page" : undefined}>{title}</Link>)}
      </nav>
      {!research && <details className="report-more" key={view} open={view === "analysts" || view === "debate" || view === "advanced"}>
        <summary>More research detail</summary>
        <nav className="workspace-tabs" aria-label="Additional report views">
          {([["analysts", "Analysts"], ["debate", "Debate"], ["advanced", "Advanced"]] as const).map(([id, title]) =>
            <Link to={`?view=${id}`} key={id} aria-current={view === id ? "page" : undefined}>{title}</Link>)}
        </nav>
      </details>}
    </div>
    {view === "overview" && <ReportOverview report={d} />}
    {view === "analysts" && <AnalystReports report={d} selected={query.get("analyst") ?? oldAnalyst?.id ?? null} />}
    {view === "debate" && <Debate report={d} />}
    {view === "forecast" && <ReportForecast report={d} />}
    {view === "evidence" && <ReportEvidence report={d} selected={query.get("snapshot")} />}
    {view === "advanced" && <Diagnostics report={d} raw={raw} />}
  </article>;
}

function RunPage({ id }: { id: string }) {
  const { data, error, loading, reload } = useApi<RunResponse>(`/runs/${encodeURIComponent(id)}`);
  const report = data && savedReport(data);
  const live = data?.live;
  const replayOf = live?.params.replay_of;
  const hasReport = Boolean(report);
  const stream = useRunStream(live && !report && !data?.job ? id : null);
  const terminal = stream.status === "done" || stream.status === "error";
  useEffect(() => {
    if (!terminal || replayOf || hasReport) return;
    const checks = [0, 400, 1200, 3000].map((delay) => window.setTimeout(reload, delay));
    return () => checks.forEach(window.clearTimeout);
  }, [terminal, replayOf, hasReport, reload]);

  if (report && data) return <SavedResearch report={report} raw={data} />;
  if (data?.job) return <Navigate to={`/analysis/${id}`} replace />;
  if (!data) return <>
    <Loading error={error} loading={loading} />
    {error && <p><button onClick={reload}>Check for a saved report</button> · <Link to="/runs">History</Link></p>}
  </>;
  const message = (live?.done && live.error) || stream.error;
  return <div className="history-page research-workspace">
    <Link to="/runs">Research history</Link>
    <h1>{replayOf ? "Analysis replay" : `${live?.params.ticker ?? "Mock"} analysis`}</h1>
    {replayOf ? <p>Replay of a <Link to={`/run/${encodeURIComponent(replayOf)}`}>saved report</Link>. No model call.</p> : <p>Mock analysis</p>}
    <section className="workspace-panel">
      <h2>Analysis progress</h2>
      <p role="status">{stream.status === "done" ? replayOf ? "Replay complete" : "Checking for the saved report…" :
        stream.status === "error" ? "Progress ended" : "Analysis in progress"}</p>
      <StageTimeline stages={stream.stages} active={!terminal} />
    </section>
    {message && <p className="error" role="alert">{message}</p>}
    {terminal && !replayOf && <button onClick={reload} disabled={loading}>Check for a saved report</button>}
    <details className="diagnostic">
      <summary>Event log ({stream.events.length})</summary>
      <pre>{stream.events.map((event) => [event.seq, event.type, event.agent, event.tool, event.name].filter(Boolean).join(" ")).join("\n")}</pre>
    </details>
  </div>;
}

export default function Run() {
  const { id = "" } = useParams();
  return <RunPage key={id} id={id} />;
}
