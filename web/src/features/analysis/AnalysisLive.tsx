import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loading } from "../../ui/components";
import { activeJob, jobStatus, type Job } from "../../lib/analysis";
import { post, useApi } from "../../lib/api";
import { dt, usd } from "../../lib/format";
import { assetPath, marketMode } from "../../lib/market";
import { label, type AgentReport } from "../../lib/report";
import { useRunStream } from "../../lib/useRunStream";
import { AnalystContent, SourceList } from "../reports/AnalystReports";
import StageTimeline, { stageLabel } from "../../ui/StageTimeline";

export default function AnalysisLive() {
  const { id = "" } = useParams();
  return <LiveWorkspace key={id} id={id} />;
}

function LiveWorkspace({ id }: { id: string }) {
  const path = `/analysis/jobs/${encodeURIComponent(id)}`;
  const result = useApi<Job>(path);
  const job = result.data;
  const active = !!job && activeJob(job);
  const stream = useRunStream(job?.events_available ? id : null);
  const [selected, setSelected] = useState<string>();
  const [cancelError, setCancelError] = useState<string>();
  const [cancelling, setCancelling] = useState(false);
  const reload = result.reload;
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(reload, 1700);
    return () => window.clearInterval(timer);
  }, [active, reload]);
  useEffect(() => {
    if (stream.status === "done" || stream.status === "error") reload();
  }, [stream.status, reload]);
  if (!job) return <div className="workspace-view"><Loading loading={result.loading} error={result.error} retry={reload} /><Link to="/runs?view=jobs">Analysis job history</Link></div>;

  const reports = new Map<string, AgentReport>();
  const analysts = new Map<string, string>();
  for (const ev of stream.events) {
    if (typeof ev.agent !== "string") continue;
    if (ev.type === "agent_started") analysts.set(ev.agent, "Researching");
    if (ev.type === "agent_failed") analysts.set(ev.agent, "Failed");
    if (ev.type === "agent_done" && ev.report) {
      analysts.set(ev.agent, "Complete");
      reports.set(ev.agent, ev.report as AgentReport);
    }
  }
  const turns = stream.events.filter((event) => event.type === "debate_turn");
  const verdict = stream.events.find((event) => event.type === "judge")?.verdict as { headline?: string; summary?: string } | undefined;
  const calls = stream.events.filter((event) => event.type === "tool_call" || event.type === "tool_result").slice(-20);
  const news = stream.events.filter((event) => event.type === "news_state").at(-1);
  const missing = stream.events.filter((event) => event.type === "tool_result" && event.ok === false).length;
  const flagged = stream.events.filter((event) => event.type === "check_flag" && event.check === "data_quality");
  const faults = stream.events.filter((event) => event.type === "error" && event.fatal === false).length;
  const selectedId = selected ?? reports.keys().next().value;
  const selectedReport = selectedId ? reports.get(selectedId) : undefined;
  const stage = stream.stages.at(-1) ?? job.stage;
  const stages = stream.stages.length ? stream.stages : job.stage ? [job.stage] : [];

  async function cancel() {
    setCancelling(true);
    setCancelError(undefined);
    try {
      await post(path + "/cancel");
      reload();
    } catch (e) {
      setCancelError(e instanceof Error ? e.message : "Could not request cancellation.");
    } finally {
      setCancelling(false);
    }
  }

  return <article className="research-workspace">
    <header className="workspace-chrome asset-context">
      <div className="asset-title"><h1><Link to={assetPath(job.ticker)}>{job.ticker}</Link> <span>Analysis progress</span></h1>
        <p className="asset-meta">{job.profile_label} · {job.horizon} · {marketMode(job.data_mode)}</p></div>
      <div className="workspace-actions"><Link to="/runs?view=jobs">Job history</Link><Link to={assetPath(job.ticker)}>Asset workspace</Link>
        {job.report_url && <Link className="analysis-primary" to={job.report_url}>Open saved report</Link>}</div>
    </header>
    <div className="workspace-view execution-grid">
      <section className="workspace-panel execution-status" aria-label="Execution status">
        <div><p className="execution-status-label" data-state={job.state} role="status">{jobStatus(job)}</p>
          <h2>{active ? stage ? stageLabel(stage) : job.state === "queued" ? "Waiting to start" : "Preparing analysis" : job.report_url ? "Research report saved" : "Analysis ended"}</h2>
          {!active && !job.report_url && job.stage && <p className="dim">Last stage · {stageLabel(job.stage)}</p>}
          <p className="dim">{job.recorded_calls} recorded model {job.recorded_calls === 1 ? "call" : "calls"} · {usd(job.tracked_usd)} tracked at list price</p>
          {job.telemetry && <p className="dim">Provider Search enabled on {job.telemetry.search_enabled_requests} requests · {job.telemetry.reported_search_queries} reported queries · {job.telemetry.returned_sources} source references</p>}</div>
        {active && !job.cancel_requested_at && <button type="button" disabled={cancelling} onClick={cancel}>{cancelling ? "Requesting…" : "Cancel analysis"}</button>}
        {job.cancel_requested_at && active && <p className="workspace-notice">An in-flight call may finish and be billed. No new model calls will start after the stop is registered.</p>}
        {job.error_message && <p className="workspace-notice" role="status">{job.error_message}</p>}
        {cancelError && <p role="alert" className="negative">{cancelError}</p>}
        {job.billing_uncertain && <p className="workspace-notice negative">Provider billing may include a call with no recorded response. Check the provider account before running again.</p>}
        {job.state === "partial" && <p className="workspace-notice">The saved report has gaps in analyst, news or debate output. Review the available findings in the report.</p>}
        {active && stream.status === "error" && <p className="workspace-notice">Detailed updates are disconnected. Saved job status is still checked.</p>}
        {result.error && <Loading error={result.error} retry={reload} />}
      </section>
      {!!stages.length && <section className="workspace-panel execution-timeline">
        <h2>Analysis timeline</h2><StageTimeline stages={stages} active={active && stream.status !== "done"} />
      </section>}
      {(active || job.events_available) && <><nav className="workspace-panel analyst-list execution-analysts" aria-label="Live analysts">
        <h2>Analysts</h2>
        {job.call_scope.analysts.map((name) => {
          const state = analysts.get(name) ?? (active ? "Waiting" : "Unavailable");
          return <button className="execution-analyst" key={name} onClick={() => setSelected(name)} aria-pressed={name === selectedId}>
            <span>{label(name)}</span><small className={state === "Failed" ? "negative" : "dim"}>{state}</small></button>;
        })}
      </nav>
      <section className="workspace-panel selected-analyst execution-findings" aria-label="Live analyst findings">
        <h2>{selectedId ? label(selectedId) : "Analyst findings"}</h2>
        {selectedReport ? <><AnalystContent r={selectedReport} mock={false} />
          {!!selectedReport.sources?.length && <section><h3>Sources</h3><SourceList items={selectedReport.sources} /></section>}</>
          : <p className="dim">{selectedId && analysts.get(selectedId) === "Failed" ? "The analyst did not return a usable report."
            : active ? "Completed reasoning and key findings appear here as each analyst finishes."
              : "No live findings are available. Saved results, when present, are in the research report."}</p>}
      </section></>}
      {(calls.length > 0 || news) && <section className="workspace-panel execution-review" aria-label="Tool activity">
        <h2>Tool activity</h2>
        {news && <p>News Researcher · {label(String(news.state))}{news.reason ? ` · ${label(String(news.reason))}` : ""}</p>}
        <ol className="report-list">{calls.map((ev) => <li key={ev.seq}>
          <strong>{label(String(ev.agent))}</strong> · {label(String(ev.tool))} · {ev.type === "tool_call" ? "Requested" : ev.ok ? "Returned" : "Unavailable"}
          {Array.isArray(ev.providers) && ev.providers.length ? ` · ${ev.providers.map((p) => label(String(p))).join(", ")}` : ""}
          {Number.isFinite(ev.ms) && ` · ${Math.round(Number(ev.ms))} ms`}
          {typeof ev.evidence_items === "number" && ` · ${ev.evidence_items} evidence items`}
          {ev.args != null && <details><summary>Arguments</summary><code>{JSON.stringify(ev.args)}</code></details>}
        </li>)}</ol>
      </section>}
      {((job.events_available && job.call_scope.debate_turns > 0) || verdict || missing > 0 || flagged.length > 0 || faults > 0) &&
        <section className="workspace-panel execution-review" aria-label="Review progress">
          <h2>Debate and verdict</h2>
          {job.call_scope.debate_turns > 0 && <p className="dim">{turns.length} of {job.call_scope.debate_turns} debate turns available in this session</p>}
          {turns.map((ev) => <details className="diagnostic" key={ev.seq}>
            <summary>{label(String(ev.side ?? "Argument"))} · {label(String(ev.turn_name ?? "Debate"))}</summary>
            <p className="workspace-prose">{typeof ev.text === "string" ? ev.text : ""}</p>
          </details>)}
          {verdict?.headline && <h3>{verdict.headline}</h3>}
          {verdict?.summary && <p className="workspace-prose">{verdict.summary}</p>}
          {(missing > 0 || flagged.length > 0 || faults > 0) && <div className="workspace-notice">
            <h3>Data and coverage</h3>
            {missing > 0 && <p>{missing} source requests returned missing or unusable data.</p>}
            {flagged.map((ev) => <p key={ev.seq}>{label(String(ev.flag))}</p>)}
            {faults > 0 && <p>{faults} nonessential stages reported an issue.</p>}
          </div>}
        </section>}
      <details className="workspace-panel execution-details">
        <summary>Execution details and retained evidence</summary>
        <p className="dim">Accepted {dt(job.created_at)} · Last updated {dt(job.updated_at)}</p>
        {job.snapshot_count > 0 && <p>{job.snapshot_count} source snapshots retained.</p>}
        <ul className="inline-list">{job.snapshot_ids?.map((snapshot) => <li key={snapshot}><Link to={`/snapshot/${snapshot}`}>Snapshot {snapshot}</Link></li>)}</ul>
        <p>{Object.entries(job.models).map(([role, model]) => `${label(role)} · ${model}`).join(" / ")}</p>
      </details>
    </div>
  </article>;
}
