import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Loading } from "../../ui/components";
import { ApiError, post, req, useApi } from "../../lib/api";

interface Summary {
  kind: string; name: string; versions: string[]; latest: string | null; active: string[];
  used_by: Record<string, string[]>; follows: string | null;
}
interface Version {
  kind: string; name: string; version: string; meta: Record<string, unknown>; body: string; used_by: string[]; path: string;
}
interface Plan {
  changes: { agent: string; file: string; field: string; from: string; to: string; version_from: string; version_to: string }[];
  message: string;
}

export function PromptList() {
  const { data, error, loading } = useApi<{ prompts: Summary[] }>("/prompts");
  if (!data) return <Loading error={error} loading={loading} />;
  const group = (k: string) => data.prompts.filter((p) => p.kind === k);
  return (
    <>
      <h1>Prompts</h1>
      <p className="dim">
        Versions are immutable. Editing saves the next version; it is used only after you point agents at it, which
        starts a new experiment.
      </p>
      {(["template", "focus"] as const).map((k) => (
        <section key={k}>
          <h2>{k === "template" ? "Templates" : "Agent focus files"}</h2>
          <table>
            <thead><tr><th>Name</th><th>Versions</th><th>In use</th></tr></thead>
            <tbody>
              {group(k).map((p) => (
                <tr key={p.name}>
                  <td><Link to={`/prompts/${p.kind}/${p.name}/${p.latest}`}>{p.name}</Link></td>
                  <td>{p.versions.join(", ")}</td>
                  <td>
                    {p.follows ? <span className="dim">follows the {p.follows} template version</span>
                      : Object.entries(p.used_by).map(([v, a]) => `${v}: ${a.join(", ")}`).join("; ") || <span className="dim">unused</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </>
  );
}

function Activate({ s, version }: { s: Summary; version: string }) {
  const candidates = s.kind === "focus" ? [s.name]
    : [...new Set(Object.values(s.used_by).flat().filter((a) => !a.includes("(via")))];
  const [agents, setAgents] = useState<string[]>([]);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [ack, setAck] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (s.follows) return <p className="dim">This template has no agent of its own: it follows the {s.follows} template version.</p>;
  const usable = candidates.filter((a) => !(s.used_by[version] ?? []).includes(a));
  if (!usable.length) return <p className="dim">Every agent that uses this prompt already uses {version}.</p>;
  const preview = async () => {
    setMsg(null);
    setAck(false);
    try {
      setPlan(await req<Plan>(`/prompts/${s.kind}/${s.name}/${version}/activation?agents=${agents.join(",")}`));
    } catch (e) {
      setPlan(null);
      setMsg((e as Error).message);
    }
  };
  const confirm = async () => {
    try {
      await post(`/prompts/${s.kind}/${s.name}/${version}/activate`, { agents, confirm: true });
      setMsg(`Done: ${agents.join(", ")} now use ${version}. The next run is a new experiment.`);
      setPlan(null);
    } catch (e) {
      setMsg(e instanceof ApiError ? e.message : String(e));
    }
  };
  return (
    <section>
      <h3>Use {version} in agents</h3>
      <p className="row">
        {usable.map((a) => (
          <label key={a}>
            <input type="checkbox" checked={agents.includes(a)}
              onChange={(e) => { setPlan(null); setAgents(e.target.checked ? [...agents, a] : agents.filter((x) => x !== a)); }} /> {a}
          </label>
        ))}
        <button onClick={preview} disabled={!agents.length}>Preview change</button>
      </p>
      {plan && (
        <div className="confirm">
          <table className="small">
            <thead><tr><th>Agent</th><th>File</th><th>Change</th><th>Agent version</th></tr></thead>
            <tbody>
              {plan.changes.map((c) => (
                <tr key={c.agent}><td>{c.agent}</td><td><code>{c.file}</code></td><td>{c.field}: {c.from} → {c.to}</td>
                  <td>{c.version_from} → {c.version_to}</td></tr>
              ))}
            </tbody>
          </table>
          <p><b>{plan.message}</b></p>
          <label><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I understand this starts a new experiment.</label>{" "}
          <button onClick={confirm} disabled={!ack}>Confirm</button>
        </div>
      )}
      {msg && <p>{msg}</p>}
    </section>
  );
}

export function PromptView() {
  const { kind = "", name = "", version = "" } = useParams();
  const nav = useNavigate();
  const sum = useApi<Summary>(`/prompts/${kind}/${name}`);
  const cur = useApi<Version>(version ? `/prompts/${kind}/${name}/${version}` : null);
  const [other, setOther] = useState("");
  const diff = useApi<{ diff: string; changed: boolean }>(other ? `/prompts/${kind}/${name}/diff?a=${other}&b=${version}` : null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [notes, setNotes] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setEditing(false);
    setOther("");
    setErr(null);
  }, [kind, name, version]);
  const s = sum.data;
  if (!s || !cur.data) return <Loading error={sum.error ?? cur.error} loading />;
  const v = cur.data;
  const save = async () => {
    setErr(null);
    try {
      const r = await post<Version>(`/prompts/${kind}/${name}`, { body: draft, notes, base: version });
      nav(`/prompts/${kind}/${name}/${r.version}`);
      sum.reload();
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  return (
    <>
      <p><Link to="/prompts">Prompts</Link> / {kind} / {name}</p>
      <h1>{name} {version}</h1>
      <p className="row">
        Versions:{" "}
        {s.versions.map((x) => (
          <Link key={x} to={`/prompts/${kind}/${name}/${x}`} className={x === version ? "current" : ""}>{x}</Link>
        ))}
      </p>
      <p>
        {v.used_by.length ? <>Used by: {v.used_by.join(", ")}.</> : <span className="dim">Not used by any agent.</span>}{" "}
        <span className="dim">File <code>{v.path}</code> · {String(v.meta.notes ?? "")}</span>
      </p>
      {!editing ? (
        <>
          <pre className="prompt">{v.body}</pre>
          <p className="row">
            <button onClick={() => { setDraft(v.body); setEditing(true); }}>New version from {version}</button>
            <label>Compare with{" "}
              <select value={other} onChange={(e) => setOther(e.target.value)}>
                <option value="">—</option>
                {s.versions.filter((x) => x !== version).map((x) => <option key={x}>{x}</option>)}
              </select>
            </label>
          </p>
          {diff.data && (diff.data.changed ? <pre className="diff">{diff.data.diff}</pre> : <p className="dim">No differences.</p>)}
          <Activate s={s} version={version} />
        </>
      ) : (
        <section>
          <p className="dim">Saving writes {name} v{Number(s.latest?.slice(1) ?? 0) + 1}. {version} stays unchanged.</p>
          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={24} spellCheck={false} aria-label="Prompt text" />
          <p className="row">
            <label>Notes <input value={notes} onChange={(e) => setNotes(e.target.value)} size={60} /></label>
            <button onClick={save}>Save as new version</button>
            <button onClick={() => setEditing(false)}>Cancel</button>
          </p>
          {err && <p className="error">{err}</p>}
        </section>
      )}
    </>
  );
}
