import { Link, useParams } from "react-router-dom";
import { Loading } from "../../ui/components";
import { useApi } from "../../lib/api";
import { label } from "../../lib/report";
import { SnapshotRecord, type SnapshotDetail } from "./ReportEvidence";

export default function Snapshot() {
  const { id = "" } = useParams();
  const { data: s, error, loading } = useApi<SnapshotDetail>(`/snapshots/${encodeURIComponent(id)}`);
  if (!s) return <Loading error={error} loading={loading} />;
  return (
    <article className="research-workspace workspace-view">
      <div className="workspace-panel snapshot-standalone">
        <Link to={`/run/${encodeURIComponent(s.run_id)}?view=evidence&snapshot=${s.id}`}>Back to report evidence</Link>
        <h1>Snapshot #{s.id} · {label(s.tool)}</h1>
        <SnapshotRecord snapshot={s} />
      </div>
    </article>
  );
}
