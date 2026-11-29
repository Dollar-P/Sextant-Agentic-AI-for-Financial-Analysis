// The server can resume its SSE buffer from a sequence cursor. Reopen with the last received sequence.
import { useEffect, useReducer } from "react";

export const EVENT_TYPES = [
  "run_started", "stage", "agent_started", "tool_call", "tool_result", "agent_tools", "search", "news_state", "news_brief", "agent_done",
  "agent_failed", "aggregate", "debate_turn", "judge", "forecast", "cost_update", "feature_done", "check_flag",
  "run_done", "error",
] as const;

export interface RunEvent {
  type: (typeof EVENT_TYPES)[number];
  run_id: string;
  seq: number;
  ts: number;
  [k: string]: unknown;
}

export interface StreamState {
  runId: string | null;
  events: RunEvent[];
  lastSeq: number;
  stages: string[];
  status: "idle" | "running" | "done" | "error";
  error: string | null;
  experimentId: number | null;
}

const initial = (runId: string | null): StreamState => ({
  runId, events: [], lastSeq: 0, stages: [], status: runId ? "running" : "idle", error: null, experimentId: null,
});

type Action = { kind: "reset"; runId: string | null } | { kind: "event"; ev: RunEvent } | { kind: "lost" };

function reducer(s: StreamState, a: Action): StreamState {
  if (a.kind === "reset") return initial(a.runId);
  if (a.kind === "lost") return s.status === "done" ? s : { ...s, status: "error", error: "Lost the event stream (the server may have restarted)." };
  const ev = a.ev;
  if (ev.run_id !== s.runId || ev.seq <= s.lastSeq) return s;
  const n: StreamState = { ...s, events: [...s.events, ev], lastSeq: ev.seq };
  if (ev.type === "stage") n.stages = [...s.stages, String(ev.name)];
  if (ev.type === "run_done") {
    n.status = "done";
    n.experimentId = (ev.experiment_id as number) ?? null;
  }
  if (ev.type === "error" && ev.fatal) {
    n.status = "error";
    n.error = String(ev.message);
  }
  return n;
}

export function useRunStream(runId: string | null): StreamState {
  const [state, dispatch] = useReducer(reducer, runId, initial);
  useEffect(() => {
    dispatch({ kind: "reset", runId });
    if (!runId) return;
    let stream: EventSource | undefined;
    let retry: number | undefined;
    let failures = 0;
    let lastSeq = 0;
    const handler = (e: Event) => {
      if (!(e instanceof MessageEvent)) return; // connection errors also use the "error" event name
      const ev = JSON.parse(e.data) as RunEvent;
      if (ev.run_id !== runId || ev.seq <= lastSeq) return;
      lastSeq = ev.seq;
      failures = 0;
      dispatch({ kind: "event", ev });
      if (ev.type === "run_done" || (ev.type === "error" && ev.fatal)) {
        stream?.close();
      }
    };
    const connect = () => {
      const source = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events?after=${lastSeq}`);
      stream = source;
      EVENT_TYPES.forEach((t) => source.addEventListener(t, handler));
      source.onerror = (e) => {
        if (e instanceof MessageEvent) return;
        source.close();
        failures += 1;
        if (failures > 3) dispatch({ kind: "lost" });
        else retry = window.setTimeout(connect, 300 * failures);
      };
    };
    connect();
    return () => {
      window.clearTimeout(retry);
      stream?.close();
    };
  }, [runId]);
  return state;
}
