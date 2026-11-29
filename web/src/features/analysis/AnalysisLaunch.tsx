import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Loading } from "../../ui/components";
import { ApiError, post, useApi } from "../../lib/api";
import { horizonLabel, type AnalysisOptions, type Preview, type ProfileChoice } from "../../lib/analysis";
import { usd } from "../../lib/format";
import { marketMode } from "../../lib/market";
import { label } from "../../lib/report";
import { useWorkspace } from "../../lib/workspace";
import { Icon } from "../../ui/Icon";

interface Quote { preview: Preview; requestId: string }

function pendingQuote(key: string): Quote | null {
  try {
    return JSON.parse(sessionStorage.getItem(key) ?? "null") as Quote | null;
  } catch {
    return null;
  }
}

export default function AnalysisLaunch({ symbol }: { symbol: string }) {
  const [open, setOpen] = useState(false);
  return <>
    <button className="analysis-primary" onClick={() => setOpen(true)}>Run Analysis</button>
    {open && <LaunchForm key={symbol} symbol={symbol} close={() => setOpen(false)} />}
  </>;
}

export function LaunchForm({ symbol, close }: { symbol: string; close?: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const nav = useNavigate();
  const research = useWorkspace().mode === "research";
  const pendingKey = `sextant:pending-analysis:${symbol}`;
  const options = useApi<AnalysisOptions>("/analysis/options");
  const [profileId, setProfile] = useState("");
  const [dataProfile, setDataProfile] = useState("");
  const [pipelineId, setPipeline] = useState("");
  const [horizon, setHorizon] = useState("");
  const [preset, setPreset] = useState("");
  const [smoke, setSmoke] = useState(false);
  const [quote, setQuote] = useState(() => pendingQuote(pendingKey));
  const [pending, setPending] = useState(!!quote);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [confirmed, setConfirmed] = useState(false);
  const [demoReview, setDemoReview] = useState(false);
  const profiles = options.data?.profiles ?? [];
  const profile = profiles.find((p) => p.id === profileId) ?? profiles.find((p) => p.id === options.data?.default_profile);
  const standardPipeline = research ? undefined : profile?.pipelines.find((p) => p.id === "swing_default");
  const pipeline = profile?.pipelines.find((p) => p.id === pipelineId) ?? standardPipeline ?? profile?.pipelines[0];
  const term = pipeline?.horizons.includes(horizon) ? horizon :
    !research && pipeline?.horizons.includes("1M") ? "1M" : pipeline?.horizons[0];
  const thinking = profile?.thinking_presets.includes(preset) ? preset : profile?.thinking_presets[0];
  const mock = profile?.provider === "mock";
  const preview = quote?.preview;
  const reviewing = !!preview || demoReview;
  const inDialog = Boolean(close);
  const wasReviewing = useRef(reviewing);
  useEffect(() => {
    const modal = dialog.current;
    modal?.showModal();
    return () => modal?.close();
  }, []);
  useEffect(() => {
    if (inDialog || reviewing || wasReviewing.current) title.current?.focus();
    wasReviewing.current = reviewing;
  }, [inDialog, reviewing]);

  function selectProfile(id: string) {
    setProfile(id);
    setPipeline("");
    setHorizon("");
    setPreset("");
    setError(undefined);
  }

  async function advance(e: FormEvent) {
    e.preventDefault();
    if (busy || (!quote && (!profile || !pipeline || !term || profile.disabled_reason))) return;
    setError(undefined);
    if (mock && !quote && !demoReview) {
      setDemoReview(true);
      return;
    }
    setBusy(true);
    try {
      if (quote) {
        if (!confirmed || !quote.preview.budget_ok) return;
        sessionStorage.setItem(pendingKey, JSON.stringify(quote));
        setPending(true);
        const run = await post<{ run_id: string }>("/analysis/jobs", { preview_id: quote.preview.preview_id, confirmed: true, request_id: quote.requestId });
        sessionStorage.removeItem(pendingKey);
        nav(`/analysis/${run.run_id}`);
        close?.();
      } else if (pipeline && mock) {
        const run = await post<{ run_id: string }>("/runs", { ticker: symbol, mode: pipeline.mode, horizon: term, pipeline: pipeline.id,
          data_profile: dataProfile || undefined });
        nav(`/run/${run.run_id}`);
        close?.();
      } else if (pipeline && profile) {
        const terms = await post<Preview>("/analysis/preview", {
          ticker: symbol, mode: pipeline.mode, horizon: term, profile_id: profile.id, pipeline_id: pipeline.id,
          think_preset: thinking ?? null, purpose: smoke ? "smoke" : "research",
          data_profile: dataProfile || undefined,
        });
        setQuote({ preview: terms, requestId: crypto.randomUUID() });
        setConfirmed(false);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status >= 400 && e.status < 500) {
        sessionStorage.removeItem(pendingKey);
        setPending(false);
      }
      setError(e instanceof Error ? e.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  const form = <form className="analysis-form" onSubmit={advance} aria-labelledby="analysis-title">
      <div className="analysis-dialog-heading">
        <h2 id="analysis-title" ref={title} tabIndex={-1}>{reviewing ? "Review and confirm" : close ? "Run analysis" : "Configure analysis"}</h2>
        {close && <button type="button" className="icon-button" disabled={busy} onClick={close} aria-label="Close analysis dialog"><Icon name="close" /></button>}
      </div>
      {close && <p className="analysis-symbol dim">{symbol}</p>}
      <div className="analysis-dialog-body">
        {!reviewing && <Loading loading={options.loading} error={options.error} retry={options.reload} />}
        {pending && <p className="workspace-notice">An earlier submission may have reached the server. Confirm again to check the same request.</p>}
        {preview ? <PreviewTerms preview={preview} research={research} /> : demoReview ? <>
          <p>Scripted demo · {horizonLabel(term ?? "")}</p>
          <dl className="analysis-terms">
            <div><dt>Model</dt><dd>Scripted mock</dd></div>
            <div><dt>Market data</dt><dd>{options.data ? marketMode(options.data.data_mode) : "Server’s configured data mode"}</dd></div>
            {dataProfile && <div><dt>Research data</dt><dd>{label(dataProfile)}</dd></div>}
            <div><dt>Model charges</dt><dd>$0</dd></div>
          </dl>
          <p className="dim">Sextant saves a sample report and excludes it from headline evaluation.</p>
        </> : pipeline && profile && <>
          <label className="execution-field">{research ? "Execution profile" : "Analysis profile"}<select value={profile.id} onChange={(e) => selectProfile(e.target.value)}>
            {profiles.map((p) => <option key={p.id} value={p.id} disabled={!!p.disabled_reason}>
              {!research && p.provider === "mock" ? "Scripted demo · no model charges" : p.label}{p.disabled_reason ? " (unavailable)" : ""}
            </option>)}
          </select></label>
          <div className="execution-fields">
            {(research || profile.pipelines.length > 1) && <label className="execution-field">{research ? "Research pipeline" : "Analysis style"}
              <select value={pipeline.id} onChange={(e) => { setPipeline(e.target.value); setHorizon(""); }}>
                {profile.pipelines.map((p) => <option key={p.id} value={p.id}>{!research && p.id === "swing_default" ? "Days to months" :
                  !research && p.id === "scalp_default" ? "Intraday" : label(p.id.replace("_default", ""))}</option>)}
              </select></label>}
            <label className="execution-field">Forecast horizon<select value={term} onChange={(e) => setHorizon(e.target.value)}>
              {pipeline.horizons.map((h) => <option key={h} value={h}>{research ? h : horizonLabel(h)}</option>)}
            </select></label>
          </div>
          {research && !!options.data?.data_profiles?.length && <label className="execution-field">Research data profile
            <select value={dataProfile} onChange={(e) => setDataProfile(e.target.value)}>
              <option value="">Standard data</option>
              {options.data.data_profiles.map((id) => <option key={id} value={id}>{label(id)}</option>)}
            </select></label>}
          {thinking && <label className="execution-field">{research ? "Thinking preset" : "Analysis depth"}<select value={thinking} onChange={(e) => setPreset(e.target.value)}>
            {profile.thinking_presets.map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select></label>}
          {mock ? <p className="dim">Scripted results · $0 model charges. Uses the server’s current market data mode.</p> : <>
            {research && <><p className="dim">{Object.entries(pipeline.models).map(([role, model]) => `${label(role)} · ${model}`).join(" / ")}</p>
              <label className="execution-consent"><input type="checkbox" checked={smoke} onChange={(e) => setSmoke(e.target.checked)} />
                Mark as a verification run and exclude from headline evaluation</label></>}
          </>}
          {mock && <DisabledProfiles profiles={profiles} />}
        </>}
        {error && <p className="workspace-notice negative" role="alert">{error}</p>}
      </div>
      {preview?.budget_ok && <label className="execution-consent analysis-approval"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
        {preview.provider === "gemini" ? "I approve this Gemini run and the tracked spending terms." : "I approve this run on the configured local model."}</label>}
      <div className="analysis-dialog-actions">
        {reviewing && !pending && <button type="button" onClick={() => { setQuote(null); setDemoReview(false); setError(undefined); }} disabled={busy}>Back to configuration</button>}
        <button className="analysis-primary" disabled={busy || (!quote && !pipeline) || (!!preview && (!confirmed || !preview.budget_ok))}>
          {busy ? "Submitting…" : preview ? "Confirm and start" : demoReview ? "Start mock analysis" : "Preview analysis"}</button>
      </div>
    </form>;

  if (!close) return <section className="product-panel analysis-inline">{form}</section>;
  return <dialog ref={dialog} className="analysis-dialog research-workspace" aria-labelledby="analysis-title"
    onCancel={(e) => { e.preventDefault(); if (!busy) close(); }}>
    {form}
  </dialog>;
}

function DisabledProfiles({ profiles }: { profiles: ProfileChoice[] }) {
  const disabled = profiles.filter((p) => p.disabled_reason);
  return disabled.length > 0 && <details className="diagnostic"><summary>Real profile availability</summary>
    <ul className="report-list">{disabled.map((p) => <li key={p.id}><strong>{p.label}</strong> · {p.disabled_reason}</li>)}</ul>
  </details>;
}

function PreviewTerms({ preview, research }: { preview: Preview; research: boolean }) {
  const { call_scope: scope, cost_components: components, observed_cost: observed } = preview;
  return <>
    <p>{preview.profile_label} · {research ? preview.horizon : horizonLabel(preview.horizon)} · {marketMode(preview.data_mode)}</p>
    {preview.data_profile && <p>Research data ? {label(preview.data_profile)}</p>}
    <dl className="analysis-metrics">
      <div><dt>{preview.stop_usd != null ? "Admission estimate" : "Configured provider charge"}</dt><dd>{usd(preview.estimated_usd)}</dd></div>
      {preview.stop_usd != null && <><div><dt>Stop before next call</dt><dd>{usd(preview.stop_usd)}</dd></div>
        <div><dt>Remaining tracked budget</dt><dd>{usd(preview.remaining_usd)}</dd></div>
        <div><dt>Total budget</dt><dd>{usd(preview.budget_usd)}</dd></div></>}
    </dl>
    {preview.stop_usd != null && components && <dl className="analysis-terms">
      <div><dt>Base estimate</dt><dd>{usd(components.base_usd)}</dd></div>
      <div><dt>Conservative Search allowance</dt><dd>{usd(components.search_allowance_usd)}</dd></div>
      {components.rounding_usd > 0.00000001 && <div><dt>Rounding allowance</dt><dd>&lt; $0.0001</dd></div>}
      <div><dt>Observed median · tracked</dt><dd>{observed?.sample_count ?
        `${usd(observed.median_tracked_usd)} across ${observed.sample_count} matching completed ${observed.sample_count === 1 ? "run" : "runs"}`
        : "No comparable completed runs in this database"}</dd></div>
    </dl>}
    {preview.stop_usd != null ? <p className="dim">A call already in progress can exceed the threshold. Tracked cost uses list prices after execution. Independently billed cost is unavailable in Sextant.</p>
      : <p className="dim">Local execution has no provider charge in Sextant’s configuration.</p>}
    <dl className="analysis-terms">
      {Object.entries(preview.models).map(([role, model]) => <div key={role}><dt>{label(role)} model</dt><dd>{model}</dd></div>)}
      {preview.think_preset && <div><dt>Thinking preset</dt><dd>{label(preview.think_preset)}</dd></div>}
      <div><dt>Execution scope</dt><dd>{scope.analysts.length} analysts{scope.news && " · news review"}{scope.debate_turns > 0 && ` · ${scope.debate_turns} debate turns`} · judge</dd></div>
      {research && <div><dt>Planning call scope</dt><dd>Up to approximately {scope.analyst_call_scope + scope.judge_call_scope} calls including repair turns{scope.possible_probes > 0 && " and capability probes"}{scope.grounding_possible && " · provider search possible"}</dd></div>}
      <div><dt>Provider availability</dt><dd>Configured · connectivity unverified</dd></div>
      {preview.purpose === "smoke" && <div><dt>Run purpose</dt><dd>Verification · excluded from headline evaluation</dd></div>}
    </dl>
    {!preview.budget_ok && <p role="alert" className="workspace-notice negative">The estimate exceeds the remaining budget or per-run stop threshold.</p>}
  </>;
}
