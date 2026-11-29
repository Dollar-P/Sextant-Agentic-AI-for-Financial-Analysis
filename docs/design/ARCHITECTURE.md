# Sextant — Architecture

> A research tool that **analyses** an asset (US stocks, crypto, gold), produces a **probabilistic forecast**, and **measures** every forecast honestly against simple baselines.
> Built plugin-first on the tested code of Funny Oracle (`github.com/Dollar-P/funny-oracle`, `main` @ `52aa69f`, 359 tests). **Not investment advice.**

---

## 1. Scope

| In scope (v1) | Out of scope (v1) |
|---|---|
| Multi-agent LLM analysis grounded in tool data | Trading, paper trading, risk engine (stay in Funny Oracle; v2 as stage plugins) |
| Forecast P10 / P50 / P90, P(up), fan chart | Portfolio management |
| Evaluation vs baselines with CIs and min-n rules | Game/show UI, characters, sounds, share cards |
| Full provenance: every number → its source | User accounts, internet deployment |
| Plugins for sources, MCP servers, features, forecasters, aggregators, metrics, checks, agents, prompts, methods, stages, pipelines | Training custom ML models |

Modes and horizons (unchanged from Funny Oracle `config.HORIZONS`):

| Mode | Horizon | Bar interval | Steps (stock / gold / crypto) |
|---|---|---|---|
| swing | 1W · 1M · 3M | 1d | 5/5/7 · 21/21/30 · 63/63/91 |
| scalp | 15m · 1h · 4h | 1m · 5m · 15m | 15 · 12 · 16 |

Local LLMs are refused for scalp (too slow for the horizon).

---

## 2. Principles

1. **Small core, everything else is a plugin.** A feature = a plugin folder + tests. If core must change, add a *generic* extension point, never feature-specific code. Test of the design: a new valuation method (Graham number) must be addable with zero edits under `core/` (MIGRATION P3).
2. **Port, don't reinvent.** Funny Oracle's behaviour is tested; port code and tests together and keep results identical unless a change is deliberate and recorded.
3. **Config over code.** Agents, tool access, weights, models, prompts, method cards and pipeline order live in YAML/Markdown, editable from the UI.
4. **The LLM never does arithmetic.** Feature plugins compute every derived number and deterministic label (`rsi_zone=oversold`, `pct_vs_sma`, `pct_to_nearest`, `atr_pct` …). Prompts tell agents to quote labels, never re-derive them. (Evidence: `LOCAL_LLM.md`.)
5. **Provenance for every number.** Every tool result is snapshotted with source, URL, `fetched_at`, `as_of`, params. Every feature records the snapshots it came from.
6. **Every forecast is compared.** Each run stores the primary forecast plus baseline forecasts for the same start price and horizon.
7. **Experiments.** A config hash of everything that can change results; metrics never mix experiments.
8. **Point-in-time.** LLM forecasts are evidence only when made forward in time. Backtests use only `point_in_time: true` sources.
9. **Small samples are labelled.** n and a CI everywhere; below the minimum n the UI says "insufficient data".

---

## 3. Layers

```
┌──────────────────────────────────────────────────────────────────────┐
│ UI (React + Vite + TS, Desk style)                                   │
│ Research · Saved reports · Research Lab · Tools                      │
│ History · Experiments · Evaluation · Registry · Models · Prompts    │
│ Plugin definitions come from the existing registry and manifests    │
└───────────────┬───────────────────────────────────▲──────────────────┘
                │ REST                              │ SSE (run events)
┌───────────────▼───────────────────────────────────┴──────────────────┐
│ API (FastAPI)  routes · RunManager · MockRunner                      │
└───────────────┬──────────────────────────────────────────────────────┘
┌───────────────▼──────────────────────────────────────────────────────┐
│ CORE                                                                 │
│ registry · pipeline runner + built-in stages · RunContext ·          │
│ contracts · LLM gateway (gemini / claude / openai_compat) ·          │
│ tool executor (MCP + snapshots) · cost & budget guard ·              │
│ experiments · events · store (SQLite) · stats                        │
└──────┬──────────────┬───────────────┬───────────────┬────────────────┘
┌──────▼─────┐ ┌──────▼──────┐ ┌──────▼──────┐ ┌──────▼──────────────┐
│ sources    │ │ algorithms  │ │ agents      │ │ prompts · methods · │
│ = MCP tools│ │ feature ·   │ │ YAML        │ │ stages · pipelines  │
│ + external │ │ forecaster ·│ │             │ │                     │
│ MCP servers│ │ aggregator ·│ │             │ │                     │
│            │ │ metric ·    │ │             │ │                     │
│            │ │ check       │ │             │ │                     │
└────────────┘ └─────────────┘ └─────────────┘ └─────────────────────┘
```

---

## 4. Plugins

All plugins live under `plugins/<kind>/<id>/` (method cards: `plugins/methods/<id>.md`). At startup the registry discovers them, validates the manifest against `core/contracts.py`, and runs the generic contract checks. Invalid plugins are **not loaded** and are listed in the UI with the reason. `POST /api/registry/reload` hot-reloads after an edit.

Common manifest fields (`plugin.yaml`):
```yaml
id: rsi                      # unique within its kind, snake_case
kind: feature                # source | feature | forecaster | aggregator | metric | check | agent | stage
version: 1.0.0               # bump on any behaviour change (part of the experiment hash)
name: Relative Strength Index
description: Momentum oscillator, 0–100.
enabled: true
params_schema:               # JSON Schema; the UI renders a form; resolved params enter the experiment hash
  type: object
  properties:
    period: {type: integer, default: 14, minimum: 2, maximum: 100}
requires_env: []             # env vars that must be set (shown as missing in the UI, never their values)
```

### 4.1 Source (data source = MCP tool)

A source plugin fetches external data. `mcp_server/server.py` exposes every enabled source as an MCP tool, so in-app agents and Claude Code (`claude mcp add sextant-data -- <repo>\.venv\Scripts\python.exe <repo>\mcp_server\server.py` (script path: `python -m` only resolves when started from the repo root)) use the same tools.

```python
# plugins/sources/get_price_history/tool.py  (abridged from the real plugin)
from core.contracts import Provenance, SourceResult

async def run(params: dict, ctx) -> SourceResult:
    # params: agent arguments validated against input_schema, merged over the input_schema and
    # params_schema defaults by the runner (core/sources.py::run_source)
    t, iv = params["ticker"], params["interval"]
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{t}/history",
                      fetched_at=ctx.now(), params=params, point_in_time=True)
    try:
        df = await asyncio.to_thread(ctx.data.fetch_ohlcv, t, iv, params.get("period"))  # shared, cached
        prov.as_of = df.index[-1].to_pydatetime()
        return SourceResult(data=price_history_payload(df, t, iv, ...), provenance=prov)  # ≤ ctx.budget bytes
    except Exception as e:
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
```
`ctx` is `core.sources.SourceContext`: `ctx.data` = the shared fetchers (`core/data`; network behind a swappable transport, fixtures in tests), `ctx.settings`, `ctx.now()`, `ctx.budget` (= `max_tool_bytes − envelope_margin_bytes`). The runner builds the LLM-facing envelope (`SourceResult.envelope()` → `{"as_of", "data"}` or `{"as_of", "error", "data": null}`) and a `ToolCall` trace entry; it never raises.
Manifest adds: `tool_name`, `input_schema`, `asset_types`, `cache_ttl_s` (informational: fetchers use the TTLs in `config/settings.yaml` by interval/kind, as Funny Oracle did), `payload_max_bytes` (the runner warns above it + 256 bytes; plugins trim to `ctx.budget`), `point_in_time` (true only if the data can be truncated to a past date — prices yes; yfinance fundamentals/news/sentiment/macro/web no).

Rules (from Funny Oracle `mcp_server`): never raise — return `{"error": ..., "data": null}` (`safe_tool`); every payload has `as_of`; compact JSON ≤ 2 KB (summary + last 20 bars, never raw history); cache TTLs: intraday 60 s, daily 15 min, slow (fundamentals/macro) 6 h; `fetch_url` keeps `assert_public_url` (no private hosts).

**Feature bundles.** A source may be a *bundle* that runs feature plugins and returns their outputs as one tool result. `get_indicators` is a bundle whose output layout is identical to Funny Oracle's `compute_all` (`last`, `signals`, `rsi14`, `macd`, `sma`, `pct_vs_sma`, `ema`, `bollinger`, `atr14`, `atr_pct`, `volume_z20`, `levels`, `pct_to_nearest`, `bars_used`), so ported prompts work unchanged:
```yaml
id: get_indicators
kind: source
bundle:
  input: get_price_history      # bars from the same shared fetcher (core/data fetch_ohlcv)
  features: [rsi, macd, sma, ema, bollinger, atr, volume_zscore, support_resistance, signal_labels]
  layout: compute_all_v1        # field mapping kept for compatibility
point_in_time: true
```

Initial sources (ported, tool names unchanged): `get_price_history`, `get_indicators` (bundle), `get_fundamentals`, `get_macro` (FRED + yfinance; public CSV fallback without key), `get_news`, `get_sentiment` (VIX, Crypto Fear & Greed, distance from 52w high), `get_onchain_lite` (CoinGecko), `web_search` (Bing News RSS → Google News RSS → DuckDuckGo), `fetch_url` (trafilatura, ≤ 1,500 chars).

### 4.2 External MCP servers (connectors)

`config/mcp_servers.yaml` registers more MCP servers (stdio or HTTP). Their tools join the catalogue as `<server>:<tool>` and are granted to agents like any source. Results from external tools are still snapshotted; provenance = `{source_id: "<server>:<tool>", url: null}` and the UI marks them "unverified source" unless the tool returns its own provenance block.

### 4.3 Algorithms

Pure, deterministic Python (seed any randomness from params). One interface, five kinds:

```python
def compute(inputs: AlgoInputs, params: Params) -> AlgoOutput: ...
```

| kind | inputs | output | initial plugins (ported from) |
|---|---|---|---|
| `feature` | bars / source payloads | named values with `description` + `unit`, or labels | `rsi`, `macd`, `sma`, `ema`, `bollinger`, `atr`, `volume_zscore`, `support_resistance`, `signal_labels` (`mcp_server/indicators.py` incl. all `label_*`) |
| `forecaster` | price, bars, σ, steps, score | `Forecast` | `monte_carlo_gbm` (`quant/montecarlo.py`), `analytic_gbm`, baselines `random_walk`, `momentum`, `sma_trend`, `quant_only` (`evaluation/baselines.py`) |
| `aggregator` | agent reports + weights | `score ∈ [-1, 1]` | `weighted_mean` (`weighted_score`: Σ wᵢ·scoreᵢ·confᵢ / Σ wᵢ·confᵢ, absent agents dropped and renormalised) |
| `metric` | evaluated forecasts | `Metric(value, n, lo, hi, label)` | `hit_rate` (Wilson), `brier`, `log_loss`, `pinball`, `band_coverage`, `mape`, `reliability`, `per_agent_accuracy` (`evaluation/metrics.py`, `stats.py`) |
| `check` | one report / one run | flags | `score_direction_consistency`, `unverified_numbers`, `data_quality` (`core/data_quality.py`) |

Manifest adds: `inputs` (declared data: `bars:<interval>:<n>`, `source:<tool>`, `feature:<id>`, `reports`, `forecasts`, `context`), `outputs` (each with `description` and `unit` — the LLM reads these), and for checks `on_fail: flag | retry | lower_confidence`.

**Feature dependencies.** A `feature:<id>` input declares that a plugin needs another feature's outputs; the caller passes them in `context["features"][<id>]` (e.g. `signal_labels` depends on `rsi`, `macd`, `sma`, `bollinger`, `atr`, `volume_zscore`; `macd` and `atr` expose `hist_recent` / `atr_pct_recent` for it). The registry rejects a plugin whose declared feature dependency is not loaded. Plugins never import each other.

`monte_carlo_gbm` keeps the Funny Oracle maths: σ = stdev of log returns (swing: daily over 1y; scalp: horizon-scale returns per `SCALP_SIGMA`, ≥ 30 returns else per-bar fallback), μ_base = 0, tilt so |S| = 1 moves the median by λ·σ over the horizon (λ = 0.5), 10,000 paths, output P10/P50/P90, P(up), fan per step.

Checks are how new **behaviour measurements** are added: e.g. "overconfidence" (confidence vs later accuracy) is a metric; "score contradicts its own key points" is a check.

### 4.4 Agents

Declarative YAML; no Python class for a standard analyst.

```yaml
# plugins/agents/valuation/agent.yaml
id: valuation
kind: agent
version: 1.0.0
name: Valuation analyst
role: valuation                      # fills {role} in the shared template
template: analyst@v1                 # prompts/templates/analyst/v1.md (ported from agents/prompts/v2/_analyst.md)
focus: v1                            # plugins/agents/valuation/focus/v1.md with ## stock / ## crypto / ## gold
model_role: analyst                  # resolved via config/models.yaml
tools:                               # per asset type; "*" = default
  stock:  [get_fundamentals, get_price_history, get_indicators]
  crypto: [get_onchain_lite, get_indicators, get_price_history]
  gold:   [get_macro, get_indicators, get_price_history]
uses_search: false                   # may use provider web search when the run's search mode is "grounded"
uses_news_brief: false               # receives the shared NewsBrief
methods: []                          # method cards to inject (§4.6)
max_turns: 8                         # overridden per mode/provider in the pipeline (scalp 3, local 4)
output_extras: null                  # optional JSON Schema for extra fields (§4.4.2)
features:                           # injected features per asset type: computed in code, listed in the user prompt
  stock: [pct_to_target, dcf_sanity, data_age]
output: report                      # report | debate | verdict | news_brief (helpers: no focus, no tools)
checks: [score_direction_consistency, unverified_numbers]
```

Initial agents (ported, **ids unchanged** so legacy data imports cleanly): `business`, `technical`, `valuation`, `macro`, `psychology` (display name "Sentiment"), plus `news_researcher`, `bull`, `bear` (debate) and `judge`. A forecast `reviewer` is postponed (MIGRATION D6). Tool maps, `uses_search` and `uses_news_brief` are copied from `agents/*.py`.

#### 4.4.1 Output contract
Ported from `core/schemas.py` (Pro / v2 variant), with an `extras` slot:
```python
class AgentOutput(BaseModel):                 # what the LLM returns
    score: float          # -1..+1, description "decimal from -1.0 to 1.0, e.g. 0.35, NOT a percentage"
    confidence: float     # 0..1
    key_points: list[str] # 3–5; each starts with "▲ ", "▼ " or "• " (direction tag, parsed by checks)
    reasoning: str        # ≤ 120 words
    sources: list[str]
    scenario_probs: ScenarioProbs   # bull/base/bear, normalised in code
    key_levels: KeyLevels           # support/resistance from tool results
    invalidation: str
    extras: dict | None             # validated against the agent's output_extras schema

class AgentReport(AgentOutput):     # stored
    agent: str; agent_version: str; prompt_id: str; model: str
    trace: list[ToolCall]; cost_usd: float; flags: list[str]; error: str | None
```
Strict variants with `ge/le` (`AgentOutputStrict`) are kept for the local provider (LM Studio ignores numeric ranges); schemas are nullable wherever the prompt permits null.

#### 4.4.2 Extras — the generic extension point for agent output
An agent can return more than the common fields (e.g. `fair_value`, `margin_of_safety_pct`) by declaring `output_extras` (JSON Schema). Core validates and stores `extras`, the UI renders them as a key/value table, and feature/metric/check plugins can read them. No core change is needed for a new kind of agent output.

### 4.5 Prompts

English. Rendered with Python `str.format_map` and a safe dict (unknown `{x}` left as is), exactly as `agents/base.py::render`.

- **Templates** `prompts/templates/<name>/v<N>.md`: shared system prompts — `analyst` (from `_analyst.md`: rules, schema guidance, research-desk rules), `news_researcher`, `bull`, `bear`, `bull_reply`, `judge`. Variables: `role, ticker, asset_type, mode, horizon, now, focus, context, search_rule, max_turns` (analyst); `ticker, asset_type, horizon, s_raw` (debate/judge).
- **Focus** `plugins/agents/<id>/focus/v<N>.md`: per-asset sections `## stock`, `## crypto`, `## gold`, selected by `focus_for()`.
- Front matter on every file: `id`, `created`, `notes`, `variables`.
- **Immutable once used** in a recorded run. Editing in the UI creates the next version; the UI shows a diff and can test a draft against a stored run in mock mode (free) or a real run (shows estimated cost).
- Starting point: Funny Oracle **v2** prompts (research-desk tone). Arena v1 prompts are not ported. Trading-only wording (`no_trade_reason`) is removed.

### 4.6 Method cards
`plugins/methods/<id>.md`: front matter `applies_to_agents`, `asset_types`, `required_features`, `version`; body = step-by-step procedure + output rules. Injected into `{context}` (`method_context()`). Selected per agent in `agent.yaml` or per run in the UI.

### 4.7 Stages
Custom pipeline stage types: `plugins/stages/<id>/` with `stage.py: async def run(ctx: RunContext, params) -> None`. They read/write typed slots on `RunContext` and emit events. A stage that fetches data itself (not through a tool) records it with `ctx.snapshot(name, tool, args, payload, provenance)` (generic, P5): it is stored like a tool snapshot when the run is saved and its id is kept in `run_json.stage_snapshots`. `price_and_sigma` uses it, so `price_now` and σ trace to a `yfinance` snapshot (bar summary, not the bars). This is how v2 trading (`signal`, `risk`, `paper_broker`) will be added from Funny Oracle `trading/` without touching core.

---

## 5. Pipelines

`pipelines/<id>.yaml`, executed by `core/pipeline.py`. Built-in stage types (ported from `orchestrator.py`): `resolve_asset`, `budget_check`, `price_and_sigma`, `data_quality`, `news`, `analysts`, `aggregate`, `debate`, `judge`, `forecast`, `record`.

```yaml
# pipelines/swing_default.yaml
id: swing_default
mode: swing
stages:
  - resolve_asset                                  # normalize + classify (core/asset.py)
  - budget_check                                   # BudgetGuard before any API call
  - price_and_sigma: {lookback: 1y}
  - data_quality                                   # stale / missing_bars / zero_volume / no_data → degraded flags
  - news: {search: auto}                           # grounded | news_search | news_tool | news_web | off
  - analysts:
      agents: [business, technical, valuation, macro, psychology]
      timeout_s: 60                                # local: LOCAL_TIMEOUT_S, timer starts when the GPU slot is acquired
      weights:
        stock:  {business: 0.25, technical: 0.15, valuation: 0.25, macro: 0.15, psychology: 0.20}
        crypto: {business: 0.15, technical: 0.25, valuation: 0.10, macro: 0.20, psychology: 0.30}
        gold:   {business: 0.10, technical: 0.20, valuation: 0.15, macro: 0.40, psychology: 0.15}
  - aggregate: {algorithm: weighted_mean}
  - debate:
      turns: [{agent: bull, turn: opening, words: 150}, {agent: bear, turn: rebuttal, words: 150},
              {agent: bull, prompt: bull_reply, turn: reply, words: 80}]
  - judge: {max_adjustment: 0.2}                   # S_final = clip(S_raw + adj, -1, 1)
  - forecast:
      primary: monte_carlo_gbm
      baselines: [random_walk, momentum, sma_trend, quant_only]   # scalp: [random_walk, momentum]
  - record
```
`pipelines/scalp_default.yaml`: technical 0.55 / macro 0.10 / psychology 0.35 for every asset type, `max_turns: 3`, no news, no debate, judge on, scalp σ per `SCALP_SIGMA`.

**Search mode** (`news: {search: auto}`), ported from `_search_mode()`: scalp → off; local provider → `news_web` (News Researcher with `web_search`/`fetch_url`); search disabled → `news_tool` (`get_news`); model supports search + function calling → `grounded`; search only → `news_search`; else `news_tool`. Backtest (`as_of`) → off.

**Failure policy**: an agent that errors or times out is kept as "absent" and dropped from the aggregate with renormalised weights; a failed debate turn ends the debate. `analysts` and `judge` are always required (config refuses a pipeline without them): if no analyst returns a report, or the judge returns no verdict, the run stops with a fatal `error` event naming the reason and nothing is recorded as a forecast (change from Funny Oracle, where a failed judge fell back to S_raw). Any other failed required stage also aborts; failures of non-required stages degrade the run with a non-fatal `error` event.

**Point-in-time mode** (`as_of`): swing only; prices truncated to bars closed at `as_of` (`trading/calendar.bar_close_time` moves to `core/calendar.py`); search, news and non-point-in-time sources refused and not even listed (`evaluation/pit_executor.py`); optional anonymised payloads.

---

## 6. LLM gateway (`core/llm/`)

Ported from `core/llm.py` (836 lines) and split: `gateway.py` (`LLM`, `run_agent`, JSON extraction/repair, retries), `providers/gemini.py`, `providers/claude.py`, `providers/openai_compat.py`, `mock.py`.

- `run_agent(agent, system, user, schema, model, tools, executor, enable_search, max_turns, thinking)` → `AgentResult` (output, trace, sources, usage, error). Final answer must be JSON matching the schema; one repair retry (`fix_json_prompt`); local: up to `LOCAL_VALIDATION_RETRIES` with a problem list.
- **Model roles** in `config/models.yaml`: `analyst` (also the news researcher) and `judge` (also bull/bear, which keep the analyst thinking level — MIGRATION D2, D3), each per mode, with default models per provider for `gemini` and local only (D9). Per-run override from the UI. Funny Oracle enforced one provider per run; P3 keeps that rule, relaxing it later is a generic core change.
- **Thinking**: Gemini `thinking_level` / Claude effort per role (`analyst: low`, `judge: medium`). Local: preset `quick` (default; all off) or `deep` (thinking only on final synthesis turns); off = `reasoning_effort: "none"`; `max_tokens` 4000 with thinking, 1000 without; `<think>` stripped; `reasoning_content` kept for the trace.
- **Concurrency**: semaphore 5 for cloud; `LOCAL_CONCURRENCY` (1) for local.
- **Capability probe** (`supports(model, "search+functions")`) cached per model.
- **Mock**: provider `mock` (`core/llm/mock.py`, `cli.py run … --mock`): deterministic, schema-shaped replies with no model and no cost; it calls the granted tools and cites only their numbers. All tests and pipeline development use it. Replaying stored runs as live event streams (Funny Oracle MockRunner) comes with the API (P5).

### 6.1 Cost & budget (`core/cost.py`, ported)
The usage ledger stores tokens, Search units and tracked list-price cost for accounted responses. Future provider
responses also write latency and nullable telemetry for operation, cached tokens, Search enabled, reported queries
and returned source references. `runs.elapsed_s` is captured just before saving, and managed job timestamps bound the
job lifecycle. The first writable SQLite open adds the nullable usage field if needed. Reads of earlier databases
remain read-only and historical values stay unset.

Prices and date ranges come from `config/models.yaml`. Thinking tokens are counted at the output rate.
The managed Gemini preview separates its base estimate from the conservative Search allowance and presents a
descriptive tracked median with a sample count. The existing admission and next-call checks use the same thresholds and
accounting as before. `cost_actual_usd` is Sextant's estimate applying a configured Search allowance. Independent provider
bills are outside this ledger. Local profiles have a configured provider charge of zero.

---

## 7. Data model (`data/sextant.db`, SQLite)

```sql
experiments(id PK, created_at, config_hash, config_json, note)          -- sha256(canonical JSON)[:16]
runs(id PK, run_id UNIQUE, experiment_id FK, created_at, ticker, asset_type, mode, horizon,
     target_time, pipeline_id, status, error, as_of NULL, degraded_json, search_mode,
     models_json, think_preset, seed, tags_json, elapsed_s, cost_usd, cost_actual_usd, source, run_json)
                                                                          -- seed: Monte Carlo seed per run; tags: e.g. ["legacy"]
snapshots(id PK, run_id, tool, args_hash, source_id, url, fetched_at, as_of,
          point_in_time BOOL, payload_zlib)                               -- extends tool_snapshots
features(run_id, plugin, version, name, value_num NULL, value_text NULL, unit, snapshot_ids_json)
agent_reports(run_id, agent, agent_version, prompt_id, model, score, confidence,
              report_json, flags_json, error)
aggregates(run_id, stage, plugin, s_raw, s_final, adjustment, confidence, detail_json)
forecasts(id PK, run_id, forecaster, version, is_primary BOOL, price_now, p10, p50, p90,
          prob_up, sigma_per_step, steps, step_label, fan_json)
evaluations(forecast_id FK, evaluated_at, actual_price, hit BOOL, in_band BOOL, abs_pct_error,
            brier, log_loss, pinball_json)
llm_usage(id PK, run_id, created_at, agent, provider, model, input_tokens, output_tokens,
          thinking_tokens, search_calls, cost_usd, latency_ms, telemetry_json)
cache(key PK, value_json, expires_at)
reports(id PK, created_at, experiment_id, period, result_json, markdown)
backtests(id PK, created_at, kind, config_json, period, status, progress, result_json, error)
```
**Read-only access** (generic extension point, P5): `core.store.connect(readonly=True)` opens the file with SQLite `mode=ro` (no schema, no commit, nothing created); `with core.store.readonly_scope():` makes every `connect()` in that context read-only, so readers that take no connection argument (report, cost, experiments) cannot write, and the TTL cache is read but never written. The API runs every GET route inside this scope.

`config_hash` covers: pipeline YAML, every used plugin `id@version` with resolved params, prompt ids, model ids per role, provider, think preset, temperature. Legacy Funny Oracle predictions import into an experiment `legacy-funny-oracle` (read-only).

---

## 8. Evaluation

### 8.1 Forward evaluation
`evaluate_due()` (ported from `core/scoreboard.py`) finds forecasts past `target_time`, fetches the actual price (`actual_price` from bars at the target), and scores the primary **and every baseline** forecast. Runs on a timer in the API process and on demand.

| Baseline | Definition |
|---|---|
| `random_walk` | same σ and horizon, no tilt — isolates the value of the LLM score |
| `momentum` | median shifted by sign(lookback return) × 0.25 σ_horizon; lookback 63 bars (swing), horizon length (scalp) |
| `sma_trend` | median shifted by sign(SMA50 − SMA200) × 0.25 σ_horizon (swing only) |
| `quant_only` | tilted by `label_score(signals)` from the deterministic labels — no LLM (swing only) |

Baseline tilt (0.25 of horizon σ) and confidence (0.6) are fixed in `config/settings.yaml` before any evaluation and are never tuned on outcomes; changing them is a new experiment (MIGRATION D1).
| coin flip | direction metrics only, 0.5 |

### 8.2 Metrics and rules
Ported from `evaluation/metrics.py`, `stats.py`, `calibration.py`, `report.py`: hit rate with Wilson 95 % CI, Brier (coin flip = 0.25), log loss, pinball for P10/P50/P90, band coverage (target 80 %), MAPE, reliability diagram, block bootstrap for differences vs baselines, non-overlapping selection and effective n, min n = 30 per bucket ("insufficient data" otherwise), multiple-comparisons note, isotonic/Platt calibration walk-forward once n ≥ 50. Per-agent accuracy, per-model leaderboard, ablation (leave-one-agent-out and no-debate, recomputed from stored reports via `aggregate` + `forecast` — no new LLM calls).

### 8.3 Leakage and backtests
Baselines and `quant_only` backtest freely over years (`evaluation/backtest.py`, a forecast backtester with the ported `PointInTimeView` guard; speed target kept: 3 years × 3 assets × 1,000 random runs < 60 s). The "random runs" are a seeded random-direction null model (`evaluation/backtest.py::random_distribution`, same fixed tilt as the D1 baselines) that gives each baseline's percentile among chance results; it is evaluation code, not a plugin and not core. LLM backtests (`evaluation/llm_backtest.py`) only on dates after the model's knowledge cutoff (`config/models.yaml`; unknown cutoff = every past date contaminated, which is the current state for every model); contaminated runs are labelled and never count towards verdicts. Local model by default for LLM backtests; paid models require a cost confirmation.

---

## 9. UI

The React, Vite and TypeScript interface in `web/` is served by the API from `web/dist`. Shared design tokens cover Light and Dark appearances. System appearance follows the operating system. Appearance, Standard or Research mode, sidebar state, watchlist and recent assets are local browser preferences. Both interface modes use the same API and research ledger.

| Page | Contents |
|---|---|
| **Home / Explore / Watchlist** | Home at `/` shows source-labelled market quotes, browser-local assets and recent reports. Search from the app shell or at `/explore`. `/asset/:ticker` shows adjusted OHLCV charts, technicals, fundamentals, macro and news. |
| **AI Analysis / Progress** | `/analysis` guides asset selection and shares its review dialog with the asset workspace. `/analysis/:id` combines live SSE findings with durable job status, cancellation and a saved report link. |
| **Reports / Settings** | `/reports` offers ticker filtering and existing cursor pagination. `/settings` sets local preferences and displays server health, configured profiles and tracked budget projections. |
| **Research Lab / History** | Saved reports at `/runs` with query filters and stable cursor pagination. Outcome availability and headline eligibility are shown separately. An Analysis jobs view shows managed lifecycle status even without a saved report. |
| **Run** | Stored verdict, one selected analyst, debate, forecast fan and baselines, and grouped saved evidence. Provenance and replay remain available. In-progress runs use the SSE stage view. |
| **Snapshot** | Provenance fields, which stage / agent / feature used it, raw payload; external MCP sources marked "unverified source". |
| **Evaluation** | Plan v2.1 applied by the existing evaluator. Shows scoped exploratory results, paired baselines, uncertainty and sample sizes, scheduled-tag status, smoke outcomes, and unresolved forecasts. The scheduled tag alone does not verify the preregistered collection schedule. |
| **Prompts** | Templates and focus files, version history, diff, "new version from vN" (saved as vN+1, never overwriting), activation with a preview of the `agent.yaml` change and an explicit "starts a new experiment" confirm. |
| **Experiments** | Saved configurations grouped by identity with readable model and setting comparisons and scoped links to results and evaluation. |
| **Tools** | Read-only plugin and method inventory, declared parameters and supported assets, registered relationships, configured pipeline stages and model pricing. The separate prompt editor remains available. |

Plugin, pipeline and connector editing, arbitrary plugin invocation and backtest controls are outside this UI milestone.

## 10. API

`api/main.py` (FastAPI). **Every GET/HEAD runs in `core.store.readonly_scope()`** and cannot write the DB (tested:
the DB file is byte-identical after every GET route). Write routes cover mock runs, evaluation refresh,
prompt changes and managed job admission/cancellation. The standard API continues to run in mock mode.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | status, DB name, offline flag |
| POST | `/api/runs` | start a **mock** run → `{run_id}`; 422 for any provider / model field; 429 when `api.max_concurrent_runs` are busy |
| GET | `/api/runs` · `/api/runs/{id}` | history (tags, `excluded_from_headline`) · detail with provenance (+ live status) |
| GET | `/api/runs/{id}/events` | SSE, replays buffered events, `Last-Event-ID` / `?after=` resume |
| POST | `/api/runs/{id}/replay` | MockRunner: replay a stored run as a live stream (no model, no writes) |
| GET | `/api/snapshots/{id}` | raw payload + provenance + users |
| GET · POST | `/api/evaluation` · `/api/evaluation/refresh` · GET `/api/evaluation/reports[/{id}]` | headline report, exclusions, pending · evaluate due · saved reports |
| GET | `/api/experiments[/{id}]` · `/api/experiments/{a}/diff/{b}` | experiments, config, flattened diff |
| GET | `/api/prompts` · `/api/prompts/{kind}/{name}[/{version}]` · `…/diff?a=&b=` | prompt versions (templates, focus files) |
| POST | `/api/prompts/{kind}/{name}` | save an edit as v<N+1> (never overwrites) |
| GET · POST | `…/{version}/activation?agents=` · `…/{version}/activate` | preview · repoint agents and bump their version (needs `confirm: true`; a new experiment); rolled back if an agent stops loading |
| GET · POST | `/api/registry` · `/api/registry/reload` · GET `/api/plugins/{kind}/{id}` | plugins and rejected plugins (reload is in memory only) |
| GET | `/api/pipelines[/{id}]` · `/api/connectors` · `/api/models` · `/api/budget` | read-only config views |
| GET | `/api/tickers/search` · `/api/history/{t}` | curated search with optional provider lookup and adjusted bars with actual interval, range and provenance. Empty valid ranges retain HTTP 200. |
| GET | `/api/assets/{t}/data/{category}` | typed technical, fundamental, macro and news views with per-item source and timestamp fields |
| GET | `/api/analysis/options` | allowed profiles, modes, horizons and configured availability |
| POST | `/api/analysis/preview` | expiring terms bound to the resolved config and budget estimate |
| GET · POST | `/api/analysis/jobs` · GET `/api/analysis/jobs/{id}` · POST `/api/analysis/jobs/{id}/cancel` | recent jobs by asset, idempotent confirmation, durable status and cooperative cancellation |

Analyst-facing market reads project shared fetchers in `api/market_data.py`. Recorded transports bypass the live cache.
Observation, upstream fetch and API response times are separate fields. The category API does not change source
tool envelopes or the historical snapshots created during research.

The managed launcher binds directly to loopback and holds the same per-DB OS lock as the real CLI. The
`analysis_v1` migration backs up older databases, adds job status and reserves a single active-job slot.
One preallocated run ID links the job, usage, snapshots and report. Startup reconciles a committed report
or marks unfinished work interrupted. Transient SSE buffers remain in memory. Gateway calls are serial for
managed runs and Gemini uses tracked spending checks at provider-call boundaries. [R3 verification and limits](../history/R3_REPORT.md).

Events (ported from `api/events.py`; every payload has `run_id`, `ts`, `seq`): `run_started`, `stage`, `news_brief`, `agent_started`, `tool_call`, `tool_result`, `search`, `agent_done`, `agent_failed`, `aggregate`, `debate_turn`, `judge`, `quant` → renamed `forecast` (adds baselines), `cost_update`, `run_done`, `error`; new: `feature_done`, `check_flag`. Replays add `replay_of`.

Not built in P5 (in the earlier sketch): `PUT` for plugins, pipelines and connectors, connector test, algorithm try,
backtests, `/api/quote`.

## 11. Folder structure

```
sextant/
├── core/
│   ├── registry.py  contracts.py  pipeline.py  context.py  stages/   # built-in stage types
│   ├── llm/         gateway.py  providers/{gemini,claude,openai_compat}.py  mock.py
│   ├── tools.py     # in-process source executor (snapshots) + MCP client + point-in-time executor
│   ├── sources.py   # source runner (envelope, never raises)   data/  # shared fetchers + fixture transport
│   ├── agents.py  features.py  context.py  record.py           # agent runner, injected features, RunContext, record
│   ├── cost.py  experiments.py  events.py  store.py  stats.py  calendar.py  asset.py
├── plugins/
│   ├── sources/<id>/      plugin.yaml  tool.py  tests/
│   ├── features/<id>/     plugin.yaml  algo.py  tests/
│   ├── forecasters/<id>/  plugin.yaml  algo.py  tests/
│   ├── aggregators/<id>/  …
│   ├── metrics/<id>/      …
│   ├── checks/<id>/       …
│   ├── agents/<id>/       agent.yaml  focus/v1.md  tests/
│   ├── methods/<id>.md
│   └── stages/<id>/       (empty in v1)
├── prompts/templates/<name>/v1.md
├── pipelines/             swing_default.yaml  scalp_default.yaml
├── config/                models.yaml  settings.yaml  mcp_servers.yaml
├── mcp_server/server.py   # exposes enabled sources as MCP tools
├── evaluation/            evaluator.py  backtest.py  llm_backtest.py  report.py  calibration.py
├── api/                   main.py  routes/  runs.py  mock_runner.py
├── web/                   React + Vite + TypeScript
│   └── src/               features/  ui/  styles/  lib/
├── templates/             plugin templates (source, feature, agent, method, stage)
├── tests/                 contracts/ (run against every plugin)  core/  fixtures/
├── scripts/               test_lmstudio.py  eval_local_llm.py  dev.ps1
├── cli.py                 # python cli.py run NVDA swing 1M [--mock]
├── data/                  local database and cache, created at runtime
├── docs/                  design/  guides/  plans/  history/
└── AGENTS.md  CLAUDE.md  README.md  .env.example
```

---

## 12. Non-functional (ported)

| Concern | Approach |
|---|---|
| Rate limits | cloud semaphore 5 + exponential backoff on 429 |
| Agent failure | timeout (60 s cloud / 240 s local) → absent, renormalise |
| Hallucination | tools-only numbers rule; deterministic labels; `unverified_numbers` check |
| Stale data | `as_of` on every payload; `data_quality` flags |
| Secrets | `.env` only; UI shows presence, never values |
| Windows | `asyncio.WindowsSelectorEventLoopPolicy` if MCP stdio subprocess issues appear; PowerShell scripts |

---

## 13. Honest expectations

Funny Oracle's first report (2026-11-20) had 0 evaluated LLM forecasts and every no-LLM strategy below buy & hold over 3 years. The most likely outcome remains that LLM forecasts do not beat `random_walk` / `momentum` reliably. Sextant exists to show that clearly either way — and to make the next idea cheap to try as a new experiment.

**Disclaimer:** research and education tool. Not financial advice.
