import type { FanSeries, Provenance } from "../ui/components";
import type { Job, Telemetry } from "./analysis";

export interface Forecast extends FanSeries {
  id: number;
  prob_up: number | null;
  sigma_per_step: number | null;
  step_label: string | null;
  provenance: Provenance;
  evaluation: {
    actual_price: number | null; hit: number | null; in_band: number | null; brier: number | null;
    abs_pct_error: number | null; log_loss?: number | null; evaluated_at: string; provenance: Provenance;
  } | null;
}

interface ToolCall {
  tool: string; args: Record<string, unknown>; latency_ms: number; result_bytes: number;
  error: string | null; snapshot_id: number | null;
}

export interface AgentReport {
  agent: string; agent_version?: string | null; prompt_id?: string | null; model?: string | null;
  score?: number | null; confidence?: number | null; weight?: number | null; error?: string | null;
  key_points?: string[]; reasoning?: string; sources?: string[]; flags?: string[];
  citations?: { resolved: { id: string; via: string; snapshot_id: number | null }[]; unresolved: string[]; uncited_key_points: number; key_points: number; available_ids: number } | null;
  trace?: ToolCall[]; extras?: Record<string, unknown> | null; invalidation?: string | null;
  scenario_probs?: { bull?: number; base?: number; bear?: number } | null;
  key_levels?: { support?: number[]; resistance?: number[] } | null;
  key_risks?: string[]; risks?: string[]; cost_usd?: number;
}

interface Verdict {
  headline?: string; summary?: string; thesis?: string; key_risks?: string[]; invalidation?: string;
  catalysts?: { date: string; event: string; impact?: string }[]; final_confidence?: number; adjustment?: number;
}

export interface SnapshotMeta {
  id: number; tool: string; source_id: string | null; url: string | null; as_of: string | null; fetched_at: string | null;
  point_in_time?: number;
}

interface Feature {
  plugin: string; version: string; name: string; value: unknown; unit: string | null;
  description: string | null; snapshot_ids: number[];
}

export interface LiveRun {
  done: boolean; kind: string; error?: string | null; params: { replay_of?: string; ticker?: string; horizon?: string };
}

interface RunDetail {
  run: {
    run_id: string; ticker: string; asset_type?: string; mode: string; horizon: string; created_at?: string | null;
    as_of?: string | null; target_time?: string | null; experiment_id?: number | null; pipeline_id?: string | null;
    tags: string[]; models: Record<string, string>; degraded?: string[]; seed?: number | null; cost_usd?: number | null;
    cost_actual_usd?: number | null; elapsed_s?: number | null; search_mode?: string | null; source?: string | null;
  };
  experiment?: { id: number; config_hash: string; config?: {
    provider?: string;
    pipeline?: { stages?: { type: string; params?: { agents?: string[]; weights?: Record<string, Record<string, number>> } }[] };
  } } | null;
  price?: { price_now: number | null; sigma_per_step: number | null; sigma_source: string | null; snapshot_id: number | null };
  scores?: { s_raw: number | null; adjustment: number | null; s_final: number | null; confidence: number | null;
    weights: Record<string, number>; aggregator: string | null };
  verdict?: Verdict | null;
  debate?: { side: string; turn?: string | null; argument?: string; strongest_opponent_point?: string }[];
  news?: { bullets?: string[]; links?: string[] } | null;
  news_state?: { state: string; reason?: string | null; model?: string } | null;
  reports?: AgentReport[];
  forecasts?: Forecast[];
  features?: Feature[];
  snapshots?: SnapshotMeta[];
  errors?: string[];
  usage?: { provider?: string | null; search_calls?: number | null }[];
  telemetry?: Telemetry;
  research_data?: { profile: string; domains: Record<string, { shared_items: number; snapshot: number | null;
    unavailable: Record<string, string> | string | null; tool_calls: number }>; shared_context_bytes: number };
  excluded_from_headline?: string[];
  live?: LiveRun | null;
}

export type RunResponse = (RunDetail | { run?: never; live: LiveRun | null }) & { job?: Job };

export function savedReport(detail: RunResponse) {
  if (!detail.run) return null;
  const stages = detail.experiment?.config?.pipeline?.stages;
  const analystStage = stages?.find(({ type }) => type === "analysts")?.params;
  const weights = detail.scores?.weights;
  const configuredWeights = weights && Object.keys(weights).length ? weights
    : detail.run.asset_type ? analystStage?.weights?.[detail.run.asset_type] : undefined;
  const expected = configuredWeights
    ? (analystStage?.agents ?? Object.keys(configuredWeights)).filter((agent) => (configuredWeights[agent] ?? 0) > 0)
    : null;
  const reports = detail.reports ?? [];
  const agents = [...new Set([...(expected ?? []), ...reports.map((r) => r.agent)])]
    .map((id) => ({ id, report: reports.find((r) => r.agent === id) }));
  const providers = [...new Set(detail.usage?.flatMap(({ provider }) => provider ? [provider] : []))];
  const provider = detail.experiment?.config?.provider ?? (providers.length === 1 ? providers[0] : null)
    ?? (detail.run.tags.includes("mock") ? "mock" : null);
  const snapshots = detail.snapshots ?? [];
  const verdict = detail.verdict && Object.keys(detail.verdict).length ? detail.verdict : null;
  return {
    ...detail, verdict, provider, agents, expected,
    volatilityFallback: detail.price?.sigma_source?.endsWith(" (horizon-scale fallback)") ?? false,
    debate: detail.debate ?? [], debateApplicable: stages ? stages.some(({ type }) => type === "debate") : null,
    forecasts: detail.forecasts ?? [], snapshots, features: detail.features ?? [], errors: detail.errors ?? [],
    priceSnapshot: snapshots.find(({ id }) => id === detail.price?.snapshot_id),
  };
}

export type SavedReport = NonNullable<ReturnType<typeof savedReport>>;

const names: Record<string, string> = {
  business: "Business", technical: "Technical", valuation: "Valuation", macro: "Macro", psychology: "Market sentiment",
  monte_carlo_gbm: "Monte Carlo", analytic_gbm: "Analytic GBM", random_walk: "Random walk", momentum: "Momentum",
  sma_trend: "SMA trend", quant_only: "Quant only", funny_oracle_mc: "Funny Oracle Monte Carlo",
  price_and_sigma: "Price and volatility", get_price_history: "Price history", get_indicators: "Technical indicators",
  get_fundamentals: "Fundamentals", get_macro: "Macro data", get_news: "News", get_sentiment: "Sentiment",
  get_onchain_lite: "On-chain metrics", web_search: "Web search", fetch_url: "Retrieved document",
  graham_fair_value: "Graham fair value", openai_compat: "Local model", mock: "Mock", gemini: "Gemini", claude: "Claude",
};

export function label(id: string): string {
  return Object.hasOwn(names, id) ? names[id] : id.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}

export function direction(score: number | null | undefined): string {
  if (score == null) return "Unavailable";
  return score > 0 ? "Upward" : score < 0 ? "Downward" : "Neutral";
}
