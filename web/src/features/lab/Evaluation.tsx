import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Loading, type Metric, MetricCell, Raw, Tags } from "../../ui/components";
import { post, useApi } from "../../lib/api";
import { dt, num, px, share, usd } from "../../lib/format";
import { label } from "../../lib/report";
import { LabHeader, outcomeLabel } from "./Lab";

interface Compare { n: number; diff?: number | null; lo?: number; hi?: number; verdict?: string | null; label?: string }
interface Cell {
  primary: string; n_runs: number; label: string; degraded_runs: number;
  forecasters: Record<string, Record<string, Metric>>;
  vs: Record<string, Compare>;
  ablation: Record<string, { n: number; brier: number | null; delta_brier_vs_full: number | null; label: string }>;
  per_model: Record<string, { brier: Metric; hit_rate: Metric }>;
}
interface Report {
  created_at: string; plan: string; n_boot: number; min_n: number; n_evaluated_runs: number; n_scheduled_runs: number;
  n_excluded_runs: number; multiple_comparisons: string; confirmatory: Record<string, Compare>; cells: Record<string, Cell>;
  smoke_tests: { run_id: string; ticker: string; horizon: string; mode: string; created_at: string; status: string; cost_usd: number | null;
    forecasts: Record<string, { is_primary: boolean | number; actual_price: number | null; prob_up: number; brier: number | null }> }[];
}
interface Pending {
  run_id: string; ticker: string; mode: string; horizon: string; target_time: string; prob_up: number;
  tags: string[]; excluded_from_headline: string[];
  outcome_state: string;
}
interface Resp { report: Report; min_n: number; excluded_by_tag: Record<string, number>; pending: Pending[] }

const ci = (v: Compare) => (v.lo != null ? `[${num(v.lo)}, ${num(v.hi)}]` : "—");
const metricHelp = {
  Brier: "Average squared error of upside probabilities. Lower is better.",
  "Hit rate (Wilson 95%)": "Share of direction calls that matched the outcome, with a Wilson 95% interval.",
  "P10–P90 coverage": "Share of actual prices within the predicted central 80% range.",
  MAPE: "Mean absolute percentage error of the median price forecast. Lower is better.",
};

function CellView({ name, c }: { name: string; c: Cell }) {
  return (
    <section className="lab-section">
      <h3>
        {cellLabel(name)} <small>{c.n_runs} primary {c.n_runs === 1 ? "outcome" : "outcomes"} · {c.degraded_runs} with data-quality flags</small>
      </h3>
      <div className="table-scroll" role="region" aria-label="Forecast metrics" tabIndex={0}><table className="report-table">
        <thead>
          <tr><th scope="col">Forecaster</th>{Object.entries(metricHelp).map(([name, description]) =>
            <th scope="col" key={name} title={description}>{name}</th>)}</tr>
        </thead>
        <tbody>
          {Object.entries(c.forecasters).map(([fid, m]) => (
            <tr key={fid} className={fid === c.primary ? "primary" : ""}>
              <td>{label(fid)}{fid === c.primary ? " (primary)" : ""}</td>
              <td><MetricCell m={m.brier} /></td>
              <td><MetricCell m={m.hit_rate} percentage /></td>
              <td><MetricCell m={m.band_coverage} percentage /></td>
              <td><MetricCell m={m.mape} percentage /></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <h4>Primary minus baseline <small>Brier score · negative favors primary</small></h4>
      <div className="table-scroll" role="region" aria-label="Baseline differences" tabIndex={0}><table className="report-table">
          <thead><tr><th>vs</th><th className="r">n</th><th className="r">Diff</th><th>CI</th><th>Label</th></tr></thead>
          <tbody>
            {Object.entries(c.vs).map(([b, v]) => (
              <tr key={b}>
                <td>{label(b)}</td><td className="r">{v.n}</td><td className="r num">{num(v.diff)}</td>
                <td className="num">{ci(v)}</td><td>{v.label}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      <details className="lab-details">
        <summary>Model, loss and ablation details</summary>
        <p className="dim">Ablations are descriptive variations on the saved sample. Calibration needs sufficient eligible outcomes.</p>
        {Object.entries(c.per_model).map(([model, values]) => <p key={model}>{model} · Brier <MetricCell m={values.brier} /></p>)}
        <div className="table-scroll"><table className="report-table"><thead><tr><th>Forecaster</th><th>Log loss</th><th>Mean quantile loss</th></tr></thead>
          <tbody>{Object.entries(c.forecasters).map(([id, m]) => <tr key={id}><td>{label(id)}</td>
            <td><MetricCell m={m.log_loss} /></td><td><MetricCell m={m.pinball} /></td></tr>)}</tbody></table></div>
        <div className="table-scroll"><table className="report-table"><thead><tr><th>Variant</th><th>Sample</th><th>Brier</th><th>Difference from full</th></tr></thead>
          <tbody>{Object.entries(c.ablation).map(([k, v]) => <tr key={k}><td>{label(k)}</td><td>{v.n}</td>
            <td>{v.brier == null ? v.label : num(v.brier)}</td><td>{num(v.delta_brier_vs_full)}</td></tr>)}</tbody></table></div>
        <Raw label="Detailed metric data (JSON)" value={c} />
      </details>
    </section>
  );
}

const cellLabel = (name: string) => name.split("|").map((s) => /^exp\d+$/.test(s) ? `Experiment ${s.slice(3)}` : label(s)).join(" · ");

function SavedReports({ scope }: { scope: string }) {
  const { data } = useApi<{ reports: { id: number; created_at: string; experiment_id: number | null }[] }>(`/evaluation/reports${scope}`);
  const [open, setOpen] = useState<number | null>(null);
  const rep = useApi<{ markdown: string }>(open != null ? `/evaluation/reports/${open}` : null);
  if (!data?.reports.length) return null;
  return (
    <>
      <h2>Saved reports</h2>
      <ul>
        {data.reports.map((r) => (
          <li key={r.id}>
            <button className="link" onClick={() => setOpen(open === r.id ? null : r.id)}>#{r.id} {dt(r.created_at)}</button>
            {r.experiment_id != null && <> · experiment {r.experiment_id}</>}
          </li>
        ))}
      </ul>
      {open != null && rep.data && <pre>{rep.data.markdown}</pre>}
    </>
  );
}

export default function Evaluation() {
  const [params, setParams] = useSearchParams();
  const experiment = params.get("experiment");
  const scope = experiment ? `?experiment=${encodeURIComponent(experiment)}` : "";
  const { data, error, loading, reload } = useApi<Resp>(`/evaluation${scope}`);
  const experiments = useApi<{ experiments: { id: number; note: string | null }[] }>("/experiments");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const refresh = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await post<{ evaluated_runs: number }>("/evaluation/refresh");
      setMsg(`Evaluated ${r.evaluated_runs} run(s).`);
      reload();
    } catch (e) {
      setMsg((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const header = <><LabHeader title="Evaluation" description="Compare forecasts with baselines and inspect which saved outcomes are eligible." />
    <div className="row lab-scope"><label>Experiment <select value={experiment ?? ""}
      onChange={(e) => setParams(e.target.value ? { experiment: e.target.value } : {})}>
      <option value="">All experiments</option>{experiments.data?.experiments.map((e) =>
        <option key={e.id} value={e.id}>{e.note || `Experiment ${e.id}`}</option>)}
    </select></label>{experiment && <Link to={`/experiments/${experiment}`}>Open experiment</Link>}</div></>;
  if (!data) return <section className="lab-page">{header}<Loading error={error} loading={loading} retry={reload} /></section>;
  const r = data.report;
  const cells = Object.entries(r.cells);
  const conf = Object.entries(r.confirmatory);
  return (
    <section className="lab-page">
      {header}
      <dl className="workspace-panel lab-summary">
        <div><dt>Headline outcomes</dt><dd>{r.n_evaluated_runs}</dd></div>
        <div><dt>Evaluated · tagged scheduled</dt><dd>{r.n_scheduled_runs}</dd></div>
        <div><dt>Minimum sample</dt><dd>{data.min_n}</dd></div>
      </dl>
      <p className="dim">Headline statistics only use eligible saved outcomes. Exclusion tags in this scope · {Object.entries(data.excluded_by_tag).map(([t, n]) => `${n} ${t}`).join(" · ")}.</p>
      <details className="workspace-panel lab-details"><summary>Evaluation rules and intervals · plan v2.1</summary>
        <p>{r.multiple_comparisons} Intervals use the configured {r.n_boot} bootstrap samples where applicable. Directional hit-rate intervals use Wilson 95%.</p>
        <p>Confirmatory interpretation requires the preregistered schedule and sample. Sextant does not verify that a manually tagged run follows that schedule. Saved outcomes retain a price and evaluation time. The exact outcome bar is unavailable.</p>
      </details>
      <h2>Exploratory forecast performance</h2>
      <details className="workspace-panel lab-details"><summary>How to read the metrics</summary>
        <dl className="settings-facts">{Object.entries(metricHelp).map(([name, description]) =>
          <div key={name}><dt>{name}</dt><dd>{description}</dd></div>)}</dl>
        <p className="dim">Open an individual forecast to see its distribution and any saved outcome.</p>
      </details>
      {cells.length ? cells.map(([k, c]) => <CellView key={k} name={k} c={c} />) : <p className="dim">No evaluated headline runs yet.</p>}
      <h2>Scheduled sample · primary vs random walk</h2>
      {conf.length ? (
        <div className="table-scroll"><table className="report-table">
          <thead><tr><th>Cell</th><th className="r">n</th><th className="r">Brier difference</th><th>Interval</th><th>Sample status</th></tr></thead>
          <tbody>
            {conf.map(([k, v]) => (
              <tr key={k}>
                <td>{cellLabel(k)}</td><td className="r">{v.n}</td><td className="r num">{num(v.diff)}</td>
                <td className="num">{ci(v)}</td><td>{v.label} · schedule unverified</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      ) : (
        <p className="dim">No scheduled run has been evaluated yet: no confirmatory cell has data.</p>
      )}
      <h2>Smoke verification runs</h2>
      <p className="dim">These outcomes remain outside the headline sample and carry no performance verdict.</p>
      {r.smoke_tests.length ? <div className="table-scroll"><table className="report-table">
        <thead><tr><th>Report</th><th>Horizon</th><th>P(up)</th><th>Actual price</th><th>Brier</th><th>Tracked cost</th></tr></thead>
        <tbody>{r.smoke_tests.map((run) => {
          const primary = Object.values(run.forecasts).find((f) => f.is_primary);
          return <tr key={run.run_id}><th scope="row"><Link to={`/run/${run.run_id}?view=forecast`}>{run.ticker} forecast</Link><small>{dt(run.created_at)}</small></th>
            <td>{run.horizon}</td><td>{share(primary?.prob_up, 1)}</td><td>{px(primary?.actual_price)}</td><td>{num(primary?.brier)}</td><td>{usd(run.cost_usd)}</td></tr>;
        })}</tbody></table></div> : <p className="dim">No smoke runs in this scope.</p>}
      <h2>Forecasts without a recorded outcome</h2>
      <p className="dim">Calendar wait and data lag reflect the configured timing policy. A due row can remain unresolved for several reasons.</p>
      <div className="row lab-scope">
        <button onClick={refresh} disabled={busy}>Evaluate due forecasts</button>
        <span className="dim">Updates due outcomes across all experiments from the price feed. Mock runs are skipped.</span>
        {msg && <span role="status">{msg}</span>}
      </div>
      {data.pending.length ? <div className="table-scroll" role="region" aria-label="Outcome status" tabIndex={0}>
        <table className="report-table">
          <thead><tr><th>Report</th><th>Horizon</th><th>Target</th><th>Outcome state</th><th>Sample</th></tr></thead>
          <tbody>
            {data.pending.map((p) => (
              <tr key={p.run_id} className={p.excluded_from_headline.length ? "excluded" : ""}>
                <th scope="row"><Link to={`/run/${p.run_id}?view=forecast`}>{p.ticker} forecast</Link></th>
                <td>{label(p.mode)} · {p.horizon}</td><td>{dt(p.target_time)}</td><td>{outcomeLabel(p.outcome_state)}</td>
                <td>{p.excluded_from_headline.length ? <Tags tags={p.excluded_from_headline} /> : "Headline eligible"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div> : <p className="dim">No unresolved forecasts in this scope.</p>}
      {data.pending.length === 200 && <p><Link to={`/runs?outcome=pending${experiment ? `&experiment=${experiment}` : ""}`}>Browse more saved forecasts</Link></p>}
      <SavedReports key={scope} scope={scope} />
      <Raw label="Detailed evaluation report (JSON)" value={r} />
    </section>
  );
}
