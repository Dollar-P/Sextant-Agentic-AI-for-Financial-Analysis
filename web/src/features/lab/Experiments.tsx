import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loading, Raw, Tags } from "../../ui/components";
import { useApi } from "../../lib/api";
import { dt, num, usd } from "../../lib/format";
import { label } from "../../lib/report";
import { ReadableValue } from "../../ui/FinancialData";
import { LabHeader } from "./Lab";

interface Exp { id: number; created_at: string; config_hash: string; note: string | null; runs: number; excluded: number;
  provider: string | null; pipeline: string | null; models: Record<string, string> }
interface Diff { a: { id: number }; b: { id: number }; changes: { key: string; a: unknown; b: unknown }[] }

const title = (e: Exp | undefined) => e ? e.note || `Experiment ${e.id}` : "Experiment";
const topLevel = (key: string) => /^(?:models\.|provider$|temperature$|think_preset$|pipeline\.(?:id|mode)$)/.test(key);

function Differences({ diff, a, b }: { diff: Diff; a: Exp | undefined; b: Exp | undefined }) {
  const table = (changes: Diff["changes"]) => <div className="table-scroll" role="region" aria-label="Configuration differences" tabIndex={0}>
    <table className="report-table"><thead><tr><th>Setting</th><th>{title(a)}</th><th>{title(b)}</th></tr></thead>
      <tbody>{changes.map((c) => <tr key={c.key}><th scope="row">{c.key.split(".").map(label).join(" · ")}</th>
        <td><ReadableValue value={c.a} /></td><td><ReadableValue value={c.b} /></td></tr>)}</tbody></table>
  </div>;
  const summary = diff.changes.filter((c) => topLevel(c.key));
  const advanced = diff.changes.filter((c) => !topLevel(c.key));
  return <section className="lab-section">
    <h2>Differences <small>{diff.changes.length} changed settings</small></h2>
    {summary.length ? table(summary) : <p className="dim">The provider, selected models and core execution settings match.</p>}
    {!!advanced.length && <details className="lab-details"><summary>Plugin, prompt and pipeline details ({advanced.length})</summary>{table(advanced)}</details>}
  </section>;
}

export function ExperimentList() {
  const { data, error, loading } = useApi<{ experiments: Exp[] }>("/experiments");
  const [a, setA] = useState<number | null>(null);
  const [b, setB] = useState<number | null>(null);
  const diff = useApi<Diff>(a != null && b != null && a !== b ? `/experiments/${a}/diff/${b}` : null);
  return (
    <section className="lab-page">
      <LabHeader title="Experiments" description="Compare saved research configurations. Forecast metrics remain grouped by experiment." />
      <Loading error={error} loading={loading} />
      {data && (data.experiments.length ? <div className="table-scroll" role="region" aria-label="Saved experiments" tabIndex={0}>
      <table className="report-table">
        <thead>
          <tr><th>Configuration</th><th>Models</th><th>Runs</th><th>Excluded runs</th><th>Compare</th></tr>
        </thead>
        <tbody>
          {data.experiments.map((e) => (
            <tr key={e.id}>
              <th scope="row"><Link to={`/experiments/${e.id}`}>{title(e)}</Link><small>{dt(e.created_at)} · {e.pipeline ? label(e.pipeline) : "Pipeline unavailable"}</small></th>
              <td>{e.provider ? label(e.provider) : "Provider unavailable"}<small>{e.models?.analyst ?? "Model unavailable"}</small>
                {e.models?.judge && e.models.judge !== e.models.analyst && <small>Judge · {e.models.judge}</small>}</td>
              <td><Link to={`/runs?experiment=${e.id}`}>{e.runs}</Link></td>
              <td>{e.excluded}</td>
              <td>
                <label><input type="radio" name="a" checked={a === e.id} aria-label={`Compare A, ${title(e)}`} onChange={() => setA(e.id)} /> A</label>{" "}
                <label><input type="radio" name="b" checked={b === e.id} aria-label={`Compare B, ${title(e)}`} onChange={() => setB(e.id)} /> B</label>
              </td>
            </tr>
          ))}
        </tbody>
      </table></div> : <p className="workspace-notice">Saved analyses create the first experiment.</p>)}
      <Loading error={diff.error} loading={diff.loading} />
      {diff.data && <Differences diff={diff.data} a={data?.experiments.find((e) => e.id === a)} b={data?.experiments.find((e) => e.id === b)} />}
    </section>
  );
}

export function ExperimentDetail() {
  const { id = "" } = useParams();
  const { data, error, loading } = useApi<Exp & { config: Record<string, unknown> }>(`/experiments/${id}`);
  const runs = useApi<{ runs: { run_id: string; created_at: string; ticker: string; horizon: string; tags: string[];
    cost_usd: number | null; elapsed_s: number | null }[] }>(`/runs?experiment=${id}&limit=10`);
  if (!data) return <Loading error={error} loading={loading} />;
  return (
    <section className="lab-page">
      <LabHeader title={title(data)} description={`Saved configuration · ${dt(data.created_at)}`} />
      <p className="row"><Link to={`/evaluation?experiment=${data.id}`}>Evaluation for this experiment</Link><Link to={`/runs?experiment=${data.id}`}>All matching runs</Link></p>
      <h2>Recent runs</h2>
      <ul className="lab-report-list">
        {runs.data?.runs.map((r) => (
          <li key={r.run_id}><Link to={`/run/${r.run_id}`}>{r.ticker} · {r.horizon}</Link> {dt(r.created_at)} <Tags tags={r.tags} />
            <small>{usd(r.cost_usd)} tracked{r.elapsed_s != null && ` · ${num(r.elapsed_s, 1)} s`}</small></li>
        ))}
      </ul>
      <h2>Model configuration</h2>
      <ReadableValue value={{ provider: data.config.provider, models: data.config.models, temperature: data.config.temperature }} />
      <details className="lab-details"><summary>Experiment identity</summary><p>Configuration hash <code>{data.config_hash}</code></p>
        <Raw label="Configuration (JSON)" value={data.config} /></details>
    </section>
  );
}
