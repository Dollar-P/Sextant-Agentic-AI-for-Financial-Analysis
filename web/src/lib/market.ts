export type DataMode = "fixture" | "live";
export type FeedStatus = "ok" | "partial" | "no_data" | "unsupported" | "unavailable";
export type Category = "technical" | "fundamentals" | "macro" | "news";

export interface Instrument {
  symbol: string; name: string; asset_type: string; source: string;
  currency: string | null; exchange: string | null; coverage: string;
}

export interface SearchResults {
  results: Instrument[]; presets: string[]; data_mode: DataMode; normalized_query?: string | null;
  remote_status: "offline" | "not_requested" | "used" | "unavailable";
}

export interface Source {
  source_id: string; url: string | null; observed_at: string | null;
  available_at: string | null; fetched_at: string | null; served_at: string;
}

export interface Candle { time: number; open: number; high: number; low: number; close: number; volume: number | null }

export interface PriceHistory {
  symbol: string; interval: string; requested_interval: string; candles: Candle[]; price_adjustment: string;
  data_mode: DataMode; status: FeedStatus; error?: string; provenance: Source | null;
  actual_range: { start: string; end: string } | null; currency: string | null; exchange: string | null;
}

export interface Metric {
  id: string; label: string; group: string; value: number | string | null; unit: string | null;
  description: string | null; plugin_id: string | null; plugin_version: string | null; source: Source;
  change_1m?: number | null; change_unit?: string | null; quality_note?: string | null; signal_label?: string | null;
}

export interface MarketArticle { headline: string; publisher: string | null; source: Source; relevance?: "issuer" | "market_context" | null }

export interface CategoryData {
  symbol: string; category: Category; status: FeedStatus; data_mode: DataMode;
  data: (Metric | MarketArticle)[]; issues: { code: string; message: string; field?: string }[];
}

export const assetPath = (symbol: string) => `/asset/${encodeURIComponent(symbol)}`;
export const marketMode = (mode: DataMode) => mode === "fixture" ? "Recorded fixture data" : "Provider data";

export function sourceName(source: string): string {
  return source === "yfinance" ? "Yahoo Finance" : source === "fred" ? "FRED" : source;
}
