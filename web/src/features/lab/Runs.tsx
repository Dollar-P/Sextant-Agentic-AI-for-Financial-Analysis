import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Loading, Tags } from "../../ui/components";
import { post, useApi } from "../../lib/api";
import { dt, num, px, share, usd } from "../../lib/format";
import { label } from "../../lib/report";
import { type Job, jobStatus } from "../../lib/analysis";
import { LabHeader, outcomeLabel } from "./Lab";

const HORIZONS: Record<string, string[]> = { swing: ["1W", "1M", "3M"], scalp: ["15m", "1h", "4h"] };

interface RunRow {
  run_id: string; experiment_id: number; created_at: string; ticker: string; mode: string; horizon: string;
  target_time: string; prob_up: number | null; p10: number | null; p50: number | null; p90: number | null;
  tags: string[]; excluded_from_headline: string[]; outcome: string; forecaster: string | null;
  outcome_state: string; provider: string; models: Record<string, string>; cost_usd: number | null; elapsed_s: number | null;
}

function NewRun({ initialTicker }: { initialTicker: string }) {
  const nav = useNavigate();
  const [ticker, setTicker] = useState(initialTicker || "NVDA");
  const [mode, setMode] = useState("swing");
  const [horizon, setHorizon] = useState("1M");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const r = await post<{ run_id: string }>("/runs", { ticker, mode, horizon });
      nav(`/run/${r.run_id}`);
    } catch (x) {
      setErr((x as Error).message);
      setBusy(false);
    }
  };
  return (
    <form className="row" onSubmit={submit} aria-label="Start a mock run">
      <label>Ticker <input value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} size={10} required /></label>
      <label>Mode{" "}
        <select value={mode} onChange={(e) => { setMode(e.target.value); setHorizon(HORIZONS[e.target.value][1]); }}>
          <option>swing</option><option>scalp</option>
        </select>
      </label>
      <label>Horizon{" "}
        <select value={horizon} onChange={(e) => setHorizon(e.target.value)}>
          {HORIZONS[mode].map((h) => <option key={h}>{h}</option>)}
        </select>
      </label>
      <button type="submit" disabled={busy}>Start mock run</button>
      {err && <span className="error">{err}</span>}
    </form>
  );
}

export default function Runs() {
  const [params, setParams] = useSearchParams();
  const ticker = params.get("ticker")?.trim().toUpperCase() ?? "";
  const jobsView = params.get("view") === "jobs";
  const [prior, setPrior] = useState<string[]>([]);
  const query = new URLSearchParams(params);
  query.delete("view"); query.delete("state"); query.set("limit", "30");
  const jobsQuery = new URLSearchParams({ limit: "100" });
  if (ticker) jobsQuery.set("ticker", ticker);
  const state = params.get("state");
  if (state) jobsQuery.set("state", state);
  const { data, error, loading, reload } = useApi<{ runs: RunRow[]; next_cursor: string | null }>(jobsView ? null : `/runs?${query}`);
  const jobs = useApi<{ jobs: Job[] }>(jobsView ? `/analysis/jobs?${jobsQuery}` : null);
  const experiments = useApi<{ experiments: { id: number; note: string | null }[] }>(jobsView ? null : "/experiments");
  const change = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const next = new URLSearchParams();
    if (jobsView) next.set("view", "jobs");
    for (const [key, raw] of new FormData(e.currentTarget)) {
      const value = String(raw).trim();
      if (!value) continue;
      if (key === "sample") next.set(value === "headline" ? "headline_only" : "tag", value === "headline" ? "true" : value);
      else next.set(key, value);
    }
    setPrior([]);
    setParams(next);
  };
  const show = (jobMode: boolean) => {
    const next = new URLSearchParams();
    if (ticker) next.set("ticker", ticker);
    if (jobMode) next.set("view", "jobs");
    setPrior([]);
    setParams(next);
  };
  const page = (cursor: string) => {
    const next = new URLSearchParams(params);
    if (cursor) next.set("cursor", cursor);
    else next.delete("cursor");
    setParams(next);
  };
  return (
    <div className="history-page lab-page">
      <LabHeader title={ticker ? `${ticker} research history` : "Research history"}
        description="Find saved reports, compare execution costs and recover interrupted analysis jobs." />
      <div className="lab-switch" role="group" aria-label="History view">
        <button aria-pressed={!jobsView} onClick={() => show(false)}>Saved reports</button>
        <button aria-pressed={jobsView} onClick={() => show(true)}>Analysis jobs</button>
      </div>
      <form className="lab-filters" aria-label="History filters" onSubmit={change}
        key={Array.from(params).filter(([key]) => key !== "cursor").map(([key, value]) => `${key}:${value}`).join("|")}>
        <label>Filter by ticker <input name="ticker" maxLength={32} defaultValue={ticker} placeholder="NVDA" /></label>
        {jobsView ? <label>Job status <select name="state" defaultValue={state ?? ""}><option value="">All states</option>
          {["queued", "running", "completed", "partial", "failed", "cancelled", "interrupted"].map((v) => <option key={v} value={v}>{label(v)}</option>)}</select></label> : <>
          <label>Provider <select name="provider" defaultValue={params.get("provider") ?? ""}><option value="">All providers</option>
            {["openai_compat", "gemini", "claude", "mock", "unknown"].map((v) => <option key={v} value={v}>{label(v)}</option>)}</select></label>
          <label>Mode <select name="mode" defaultValue={params.get("mode") ?? ""}><option value="">All modes</option><option value="swing">Swing</option><option value="scalp">Scalp</option></select></label>
          <label>Horizon <select name="horizon" defaultValue={params.get("horizon") ?? ""}><option value="">All horizons</option>
            {Object.values(HORIZONS).flat().map((v) => <option key={v}>{v}</option>)}</select></label>
          <label>Sample <select name="sample" defaultValue={params.get("headline_only") === "true" ? "headline" : params.get("tag") ?? ""}>
            <option value="">All runs</option><option value="headline">Headline eligible</option><option value="scheduled">Tagged scheduled</option>
            <option value="smoke">Smoke</option><option value="mock">Mock</option><option value="legacy">Legacy</option></select></label>
          <label>Outcome <select name="outcome" defaultValue={params.get("outcome") ?? ""}><option value="">Any outcome</option>
            <option value="evaluated">Evaluated</option><option value="pending">Awaiting outcome</option><option value="unavailable">Unavailable</option></select></label>
          <label>Experiment <select name="experiment" defaultValue={params.get("experiment") ?? ""} key={experiments.data ? "ready" : "loading"}>
            <option value="">All experiments</option>{experiments.data?.experiments.map((e) => <option key={e.id} value={e.id}>{e.note || `Experiment ${e.id}`}</option>)}</select></label>
          <label>From (UTC) <input name="date_from" type="date" defaultValue={params.get("date_from") ?? ""} /></label>
          <label>Through (UTC) <input name="date_to" type="date" defaultValue={params.get("date_to") ?? ""} /></label>
        </>}
        <div className="row"><button>Apply</button><Link to={jobsView ? "?view=jobs" : "/runs"} onClick={() => setPrior([])}>Clear</Link></div>
      </form>
      {jobsView && <><Loading error={jobs.error} loading={jobs.loading} retry={jobs.reload} />
        {!!jobs.data?.jobs.length && <div className="table-scroll" role="region" aria-label="Analysis jobs" tabIndex={0}><table className="report-table">
          <thead><tr><th>Asset</th><th>Submitted</th><th>Provider</th><th>Job status</th><th>Tracked cost</th><th>Report</th></tr></thead>
          <tbody>{jobs.data.jobs.map((job) => <tr key={job.run_id}>
            <th scope="row"><Link to={`/analysis/${job.run_id}`}>{job.ticker} analysis</Link></th><td>{dt(job.created_at)}</td>
            <td>{job.profile_label}</td><td>{jobStatus(job)}</td><td>{usd(job.tracked_usd)}</td>
            <td>{job.report_url ? <Link to={job.report_url}>Open report</Link> : "Unavailable"}</td>
          </tr>)}</tbody></table></div>}
        {jobs.data && !jobs.data.jobs.length && <p className="workspace-notice">No matching analysis jobs.</p>}
      </>}
      <Loading error={error} loading={loading && !data} retry={reload} />
      {data && (data.runs.length ? (
        <div className="table-scroll" role="region" aria-label="Saved research reports" tabIndex={0}>
        <table className="report-table history-table">
          <thead><tr><th>Report</th><th aria-sort="descending">Run time ↓</th><th>Horizon</th><th className="r">P(up)</th>
            <th className="r">P10 / P50 / P90</th><th>Outcome and sample</th><th>Execution</th><th>Experiment</th></tr></thead>
          <tbody>
            {data.runs.map((r) => (
              <tr key={r.run_id}>
                <th scope="row"><Link to={`/run/${r.run_id}`}>{r.ticker} report</Link><small><Tags tags={r.tags} /></small></th>
                <td>{dt(r.created_at)}</td><td>{label(r.mode)} · {r.horizon}</td>
                <td className="r">{share(r.prob_up)}</td>
                <td className="r">{px(r.p10)} / {px(r.p50)} / {px(r.p90)}</td>
                <td>{outcomeLabel(r.outcome_state)}<small>{r.excluded_from_headline.length ? "Excluded from headline" : "Headline eligible"}</small></td>
                <td>{label(r.provider)}{r.models.analyst && <small>{r.models.analyst.replace(/^local:/, "")}</small>}
                  <small>{usd(r.cost_usd)} tracked{r.elapsed_s != null && ` · ${num(r.elapsed_s, 1)} s`}</small></td>
                <td>{r.experiment_id != null ? <Link to={`/experiments/${r.experiment_id}`}>#{r.experiment_id}</Link> : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      ) : <div className="history-empty"><h2>{ticker ? `No matching reports for ${ticker}` : "No saved reports"}</h2>
        <p>{ticker ? "Clear the ticker or tag filter to browse other reports." : "Saved reports will appear here when an analysis finishes."}</p></div>)}
      {data && (data.next_cursor || prior.length > 0) && <div className="row lab-pagination">
        {prior.length > 0 && <button onClick={() => { page(prior.at(-1) ?? ""); setPrior(prior.slice(0, -1)); }}>Previous page</button>}
        {data.next_cursor && <button onClick={() => { setPrior([...prior, params.get("cursor") ?? ""]); page(data.next_cursor!); }}>Next page</button>}
      </div>}
      {!jobsView && <details className="mock-launch">
        <summary>Mock analysis</summary><p className="dim">Preview the analysis workflow with a scripted model at no cost.</p>
        <NewRun key={ticker} initialTicker={ticker} />
      </details>}
    </div>
  );
}
