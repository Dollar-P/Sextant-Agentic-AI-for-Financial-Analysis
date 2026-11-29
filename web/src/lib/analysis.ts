import type { DataMode } from "./market";

export interface PipelineChoice {
  id: string; mode: string; horizons: string[]; models: Record<string, string>;
}

export interface ProfileChoice {
  id: string; label: string; provider: string; disabled_reason: string | null;
  thinking_presets: string[]; pipelines: PipelineChoice[];
}

export interface AnalysisOptions { data_mode: DataMode; default_profile: string; profiles: ProfileChoice[]; data_profiles?: string[] }

interface CallScope {
  analysts: string[]; debate_turns: number; judge: boolean; news: boolean; possible_probes: number;
  analyst_call_scope: number; judge_call_scope: number; grounding_possible: boolean;
}

interface Terms {
  ticker: string; mode: string; horizon: string; pipeline_id: string; profile_id: string; profile_label: string;
  data_profile?: string; provider: string; models: Record<string, string>; data_mode: "fixture" | "live"; think_preset: string | null;
  purpose: string; estimated_usd: number; budget_usd: number; remaining_usd: number; stop_usd: number | null;
  budget_basis: string; budget_ok: boolean; call_scope: CallScope;
  cost_components?: { base_usd: number; search_allowance_usd: number; rounding_usd: number };
  observed_cost?: { sample_count: number; median_tracked_usd: number | null };
}

export interface Preview extends Terms { preview_id: string; expires_in_seconds: number }

export interface Job extends Terms {
  run_id: string; state: keyof typeof states; created_at: string; updated_at: string;
  stage: string | null; cancel_requested_at: string | null; error_message: string | null;
  billing_uncertain: boolean; tracked_usd: number; recorded_calls: number; snapshot_count: number;
  report_url: string | null; events_available?: boolean; snapshot_ids?: number[];
  telemetry?: Telemetry;
}

export interface Telemetry {
  measured_requests: number; probes: number; repairs: number; input_tokens: number; output_tokens: number;
  thinking_tokens: number; request_ms: number; cached_input_tokens: number | null; cache_reports: number;
  search_enabled_requests: number; reported_search_queries: number; returned_sources: number;
}

const states = {
  queued: "Waiting", running: "In progress", completed: "Complete", partial: "Complete with gaps",
  failed: "Failed", cancelled: "Cancelled", interrupted: "Interrupted",
} as const;

export const activeJob = (job: Job) => job.state === "queued" || job.state === "running";
export const jobStatus = (job: Job) => activeJob(job) && job.cancel_requested_at ? "Cancellation requested" : states[job.state];

export const analysisPath = (symbol: string) => `/analysis?ticker=${encodeURIComponent(symbol)}`;

const horizonLabels: Record<string, string> = {
  "1W": "1 week", "1M": "1 month", "3M": "3 months", "15m": "15 minutes", "1h": "1 hour", "4h": "4 hours",
};

export function horizonLabel(horizon: string): string {
  return horizonLabels[horizon] ?? horizon;
}
