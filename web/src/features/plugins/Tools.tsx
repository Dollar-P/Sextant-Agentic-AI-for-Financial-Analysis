import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Loading, Raw } from "../../ui/components";
import { useApi } from "../../lib/api";
import { type AnalysisOptions } from "../../lib/analysis";
import { usd } from "../../lib/format";
import { label } from "../../lib/report";
import { ReadableValue } from "../../ui/FinancialData";

interface Entry { kind: string; id: string; version: string; name: string; description: string; enabled: boolean;
  requires_env: Record<string, boolean>; reason?: string }
interface Registry { plugins: Entry[]; method_details: Entry[]; rejected: { kind: string; id: string; path: string; reason: string }[] }
interface Definition extends Entry { manifest: Record<string, unknown>; pipelines?: string[]; agents?: string[]; feature_dependencies?: string[] }
interface SchemaField { type?: string | string[]; description?: string; default?: unknown; enum?: unknown[]; minimum?: number; maximum?: number }
interface Schema { properties?: Record<string, SchemaField>; required?: string[] }
interface Pipeline { id: string; mode: string; required_stages: string[]; stages: { type: string; params: Record<string, unknown> }[] }
interface Model { id: string; provider: string; price_in: number; price_out: number; price_search: number; cutoff: string | null;
  observed_costs: Record<string, { sample_count: number; median_tracked_usd: number | null }> }

const kinds: Record<string, string> = {
  source: "Data sources", feature: "Financial features", forecaster: "Forecasters", aggregator: "Aggregators",
  metric: "Evaluation metrics", check: "Checks", agent: "Research agents", method: "Research methods", stage: "Custom stages",
};
const state = (entry: Entry) => entry.reason ? "Rejected" : !entry.enabled ? "Disabled" :
  Object.values(entry.requires_env).includes(false) ? "Enabled · configuration missing" : "Enabled";

function Fields({ title, value }: { title: string; value: unknown }) {
  const schema = value as Schema | undefined;
  const properties = Object.entries(schema?.properties ?? {});
  if (!properties.length) return null;
  return <section className="lab-section"><h3>{title}</h3><dl className="tool-fields">
    {properties.map(([key, field]) => <div key={key}>
      <dt>{label(key)} <small>{Array.isArray(field.type) ? field.type.join(" or ") : field.type}{schema?.required?.includes(key) && " · required"}</small></dt>
      <dd>{field.description && <p>{field.description}</p>}
        {field.default !== undefined && <span>Default <ReadableValue value={field.default} /></span>}
        {!!field.enum?.length && <small>Options · {field.enum.map(String).join(", ")}</small>}
        {(field.minimum != null || field.maximum != null) && <small>Range · {field.minimum ?? "—"} to {field.maximum ?? "—"}</small>}
      </dd>
    </div>)}
  </dl></section>;
}

function PluginDetails({ entry }: { entry: Entry }) {
  const { data, error, loading } = useApi<Definition>(entry.reason ? null : `/plugins/${entry.kind}/${encodeURIComponent(entry.id)}`);
  const manifest = data?.manifest;
  const related = { pipelines: data?.pipelines, agents: data?.agents,
    financial_features: data?.feature_dependencies, methods: manifest?.methods, required_features: manifest?.required_features };
  return <section className="workspace-panel tool-detail" aria-label="Plugin details">
    <div className="tool-detail-title"><div><small>{kinds[entry.kind] ?? label(entry.kind)}</small><h2>{entry.name}</h2></div><span>{state(entry)}</span></div>
    <p>{entry.description}</p>
    <p className="dim">{entry.id}{entry.version && ` · Version ${entry.version}`}</p>
    {entry.reason && <p className="workspace-notice">{entry.reason}</p>}
    <Loading error={error} loading={loading} />
    {manifest && <>
      <ReadableValue value={Object.fromEntries(Object.entries({
        supported_assets: manifest.asset_types ?? undefined, modes: manifest.modes ?? undefined,
        result_type: manifest.output ?? undefined, unit: manifest.unit ?? undefined,
        minimum_sample: manifest.min_n ?? undefined,
      }).filter(([, value]) => value !== undefined))} field="summary" />
      <Fields title="Inputs" value={manifest.input_schema} />
      <Fields title="Parameters" value={manifest.params_schema} />
      {Object.entries({ inputs: manifest.inputs ?? manifest.reads, outputs: manifest.outputs ?? manifest.writes,
        available_tools: manifest.tools, published_flags: manifest.flags, available_features: manifest.features,
      }).filter(([, value]) => value && Object.keys(value as object).length > 0).map(([key, value]) =>
        <section key={key} className="lab-section"><h3>{label(key)}</h3><ReadableValue value={value} /></section>)}
      {Object.values(related).some((v) => Array.isArray(v) && v.length > 0) && <section className="lab-section">
        <h3>Related plugins and pipelines</h3>
        <dl className="financial-fields">{Object.entries(related).flatMap(([key, v]) => Array.isArray(v) && v.length
          ? [<div key={key}><dt>{label(key)}</dt><dd>{v.map((item) => label(String(item))).join(", ")}</dd></div>] : [])}</dl>
      </section>}
      <Raw label="Declared manifest (JSON)" value={manifest} />
    </>}
  </section>;
}

function Inventory() {
  const { data, error, loading } = useApi<Registry>("/registry");
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState("");
  const items: Entry[] = data ? [...data.plugins, ...data.method_details, ...data.rejected.map((r) => ({
    kind: r.kind, id: r.id ?? r.path, name: label(r.id ?? r.path), version: "", description: "",
    enabled: false, requires_env: {}, reason: r.reason,
  }))] : [];
  const key = (entry: Entry) => `${entry.kind}/${entry.id}/${entry.reason ?? ""}`;
  const shown = items.filter((p) => (!kind || p.kind === kind) && (!status || state(p).startsWith(status)) &&
    `${p.name} ${p.id} ${p.description}`.toLowerCase().includes(search.trim().toLowerCase()));
  const current = shown.find((p) => key(p) === selected) ?? shown[0];
  return <>
    <div className="lab-filters">
      <label>Find a plugin <input type="search" placeholder="e.g. Relative Strength Index" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
      <label>Category <select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All categories</option>
        {Object.entries(kinds).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label>Status <select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Any status</option>
        {["Enabled", "Disabled", "Rejected"].map((s) => <option key={s}>{s}</option>)}</select></label>
    </div>
    <Loading error={error} loading={loading} />
    {data && (current ? <div className="tool-split">
      <nav className="tool-nav" aria-label="Available plugins">
        {shown.map((item, index) => <button key={`${key(item)}+${index}`} aria-pressed={item === current} onClick={() => setSelected(key(item))}>
          <span>{item.name}</span><small>{kinds[item.kind] ?? label(item.kind)} · {state(item)}</small>
        </button>)}
      </nav>
      <PluginDetails key={key(current)} entry={current} />
    </div> : <p className="workspace-notice">No plugins match those filters.</p>)}
  </>;
}

const stageNames: Record<string, string> = {
  resolve_asset: "Resolve asset and horizon", price_and_sigma: "Record price and volatility", budget_check: "Check spending limits",
  data_quality: "Check data quality", news: "Resolve news sources", analysts: "Run research analysts",
  aggregate: "Combine analyst scores", debate: "Record opposing arguments", judge: "Form the final thesis",
  forecast: "Compute forecast and baselines", record: "Save research and evidence",
};

function Pipelines() {
  const { data, error, loading } = useApi<{ pipelines: Pipeline[] }>("/pipelines");
  const [id, setId] = useState("");
  const pipe = data?.pipelines.find((p) => p.id === id) ?? data?.pipelines[0];
  return <><Loading error={error} loading={loading} />{pipe && <>
    <div className="row lab-scope"><label>Pipeline <select value={pipe.id} onChange={(e) => setId(e.target.value)}>
      {data?.pipelines.map((p) => <option key={p.id} value={p.id}>{label(p.id)}</option>)}</select></label></div>
    <ol className="pipeline-list">{pipe.stages.map((stage, i) => <li key={`${stage.type}-${i}`}>
      <h3>{stageNames[stage.type] ?? label(stage.type)}</h3>
      {Object.keys(stage.params).length > 0 && <details><summary>Stage configuration</summary><ReadableValue value={stage.params} /></details>}
    </li>)}</ol>
  </>}</>;
}

function Models() {
  const options = useApi<AnalysisOptions>("/analysis/options");
  const models = useApi<{ models: Model[]; default_provider: string }>("/models");
  return <>
    <h2>Analysis profiles</h2><p className="dim">These profiles supply the model choices in Run Analysis. A configured profile may still need a connectivity check.</p>
    <Loading error={options.error} loading={options.loading} />
    {options.data && <div className="table-scroll" role="region" aria-label="Analysis profiles" tabIndex={0}>
      <table className="report-table"><thead><tr><th>Profile</th><th>Pipeline and horizons</th><th>Selected models</th><th>Status</th></tr></thead>
        <tbody>{options.data.profiles.map((p) => <tr key={p.id}><th scope="row">{p.label}</th>
          <td>{p.pipelines.map((pipe) => <div key={pipe.id}>{label(pipe.id)} · {pipe.horizons.join(", ")}</div>)}</td>
          <td>{p.pipelines.map((pipe) => <div key={pipe.id}>{Object.entries(pipe.models).map(([role, model]) =>
            <small key={role}>{label(role)} · {model.replace(/^local:/, "")}</small>)}</div>)}</td>
          <td>{p.disabled_reason ?? "Available in this workspace"}</td></tr>)}</tbody>
      </table></div>}
    <h2>Configured list prices</h2><p className="dim">Historical cost is the tracked median of up to ten completed runs by mode and analyst model. Provider bills are not collected here.</p>
    <Loading error={models.error} loading={models.loading} />
    {models.data && <div className="table-scroll" role="region" aria-label="Model pricing and history" tabIndex={0}>
      <table className="report-table"><thead><tr><th>Model</th><th>Input / 1M</th><th>Output / 1M</th><th>Search / query</th><th>Observed tracked cost</th></tr></thead>
        <tbody>{models.data.models.map((m) => <tr key={m.id}><th scope="row">{m.id === "local:" ? "Local model pricing" : m.id}<small>{label(m.provider)}</small></th>
          <td>{usd(m.price_in)}</td><td>{usd(m.price_out)}</td><td>{usd(m.price_search)}</td>
          <td>{Object.entries(m.observed_costs).map(([mode, cost]) => <small key={mode}>{label(mode)} · {cost.sample_count ?
            `${usd(cost.median_tracked_usd)} · n=${cost.sample_count}` : "No recorded sample"}</small>)}</td></tr>)}</tbody>
      </table></div>}
  </>;
}

interface ProviderState {
  id: string;
  enabled: boolean;
  credentials: string;
  status: string;
  cache: string;
  observed_at: string | null;
  capabilities: Record<string, string[]>;
}

function DataProviders() {
  const { data, error, loading, reload } = useApi<{ providers: ProviderState[]; configuration: string }>("/data-providers");
  return <section className="lab-section">
    <h2>Research data providers</h2>
    <Loading error={error} loading={loading} retry={reload} />
    {data && <>
      <p className="dim">Edit <code>{data.configuration}</code> to change provider availability and routing. Credential values are configured locally.</p>
      <div className="table-scroll" role="region" aria-label="Data providers" tabIndex={0}>
        <table className="report-table">
          <thead><tr><th>Provider</th><th>Configuration</th><th>Capabilities and assets</th><th>Last request</th><th>Cache</th></tr></thead>
          <tbody>{data.providers.map((provider) => <tr key={provider.id}>
            <th scope="row">{label(provider.id)}</th>
            <td>{provider.enabled ? "Enabled" : "Disabled"} ? {label(provider.credentials)}</td>
            <td>{Object.entries(provider.capabilities).map(([capability, assets]) =>
              <div key={capability}>{label(capability)} ? {assets.join(", ")}</div>)}</td>
            <td>{label(provider.status)}{provider.observed_at && <small> ? {new Date(provider.observed_at).toLocaleString()}</small>}</td>
            <td>{label(provider.cache)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </>}
  </section>;
}

export default function Tools() {
  const [query] = useSearchParams();
  const view = query.get("view");
  return <section className="lab-page">
    <header className="lab-header"><div><h1>Plugins</h1><p className="dim">Explore registered data sources, research methods and system configuration.</p></div>
      <nav aria-label="Tools views" className="workspace-tabs">
        <Link to="/tools" aria-current={!view ? "page" : undefined}>Plugin inventory</Link>
        <Link to="/tools?view=data" aria-current={view === "data" ? "page" : undefined}>Data providers</Link>
        <Link to="/tools?view=pipelines" aria-current={view === "pipelines" ? "page" : undefined}>Pipelines</Link>
        <Link to="/tools?view=models" aria-current={view === "models" ? "page" : undefined}>Models and costs</Link>
        <Link to="/prompts">Prompt editor</Link>
      </nav></header>
    {view === "pipelines" ? <Pipelines /> : view === "models" ? <Models /> : view === "data" ? <DataProviders /> : <Inventory />}
  </section>;
}
