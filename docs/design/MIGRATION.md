# Migration plan — Funny Oracle → Sextant

- Source (read-only): `D:\funny-price-prediction-project` = `github.com/Dollar-P/funny-oracle`
- Target: `D:\sextant` = `github.com/Dollar-P/sextant`
- Mapping checked against GitHub `main` @ `52aa69f` (2026-11-20, 289 files, `pytest -q` 359 passed). The P0 inventory (`docs/old_inventory.md`) found that local `main` is `4bfb158`. Its code is identical to GitHub; only two README commits are missing. `pro` is already merged, and `data/oracle.db` is local only. **Where this file and the inventory disagree, the inventory wins.**

Approach: **port tested code into plugin shape, with its tests.** A ported module is done when its old tests pass in the new layout (adapted imports only) and results are identical on the same fixtures. Behaviour changes are separate, deliberate commits, listed in §2.

## 1. Mapping

### Core
| Old | New | Notes |
|---|---|---|
| `config.py` | `config/models.yaml`, `config/settings.yaml`, `pipelines/*.yaml`, `.env` | drafts in this repo; fixes in §4 |
| `core/schemas.py` | `core/contracts.py` | Pro (v2) variants become the only variants; drop `_HidesProDefaults`, Arena `VerdictOutput.headline` "witty"; add `extras`, `flags`, plugin versions; keep `*Strict` for local |
| `core/llm.py` | `core/llm/gateway.py` + `providers/{gemini,claude,openai_compat}.py` | behaviour identical; port `tests/test_llm.py`, `test_local_llm.py` |
| `core/mcp_client.py`, `core/snapshots.py`, `evaluation/pit_executor.py` | `core/tools.py` | one executor stack: MCP → snapshot (always on, not Pro-only) → optional point-in-time; port `test_mcp_client.py` and the P7 point-in-time executor tests |
| `core/cost.py` | `core/cost.py` | prices from `config/models.yaml` (prefix match kept); port `test_cost.py` |
| `core/experiments.py` | `core/experiments.py` | same hash function; config now includes plugin versions; port `test_p1_foundation::test_experiments_hash_and_idempotence` |
| `core/events.py`, `api/events.py` | `core/events.py` | port `test_events.py`; `quant` → `forecast` event |
| `core/db.py`, `core/cache.py` | `core/store.py` | new schema (ARCHITECTURE §7); no Arena/Pro "worlds" |
| `core/asset.py` | `core/asset.py` + stage `resolve_asset` | new unit test (the old repo has none) |
| `core/data_quality.py` | `plugins/checks/data_quality/` + stage `data_quality` | now runs for every run (§2 D5); port `test_p1_foundation::test_data_quality_flags` |
| `trading/calendar.py` (`bar_close_time`, sessions) | `core/calendar.py` | needed for point-in-time; port the calendar tests from `tests/pro/test_p4_broker.py` |
| `orchestrator.py` | `core/pipeline.py` + `core/stages/*` + `pipelines/*.yaml` | port `tests/test_orchestrator.py` as pipeline tests |
| `core/seeds.py`, `data/seeds.json`, `tests/fakes.py`, `tests/pro/fakes_pro.py`, `tests/pro/synth.py` | `tests/fixtures/`, `core/llm/mock.py` | mock LLM + fake executors; `seeds.json` is the v1 schema and needs converting or re-recording |

### Sources (`mcp_server/`)
| Old tool (`server.py`) | New plugin | Notes |
|---|---|---|
| `get_price_history` (+ `price_history_payload`) | `plugins/sources/get_price_history/` | `point_in_time: true` |
| `get_indicators` | `plugins/sources/get_indicators/` (bundle) | output layout identical to `compute_all` |
| `get_fundamentals` | `plugins/sources/get_fundamentals/` | `point_in_time: false` |
| `get_macro` | `plugins/sources/get_macro/` | FRED key optional (public CSV fallback) |
| `get_news` | `plugins/sources/get_news/` | `point_in_time: false` |
| `get_sentiment` | `plugins/sources/get_sentiment/` | VIX, Fear & Greed, 52w distance |
| `get_onchain_lite` | `plugins/sources/get_onchain_lite/` | CoinGecko |
| `web_search`, `fetch_url` (`web_tools.py`) | `plugins/sources/web_search/`, `fetch_url/` | keep `assert_public_url`; port `test_web_tools.py` |
| `data_sources.py` (`fetch_ohlcv`, …) | `core/data/` shared fetchers used by source plugins | caching + TTLs |
| `safe_tool`, size cap | source runner in core | `MAX_TOOL_BYTES = 2048`; envelope `{"as_of", "data"}` / `{"as_of", "error", "data": null}` unchanged |
Port `tests/test_mcp_tools.py`. The old tests are **live**, so the offline fixtures must be recorded first; live tests go behind `-m live`.

### Algorithms
| Old | New |
|---|---|
| `mcp_server/indicators.py` `rsi`, `macd`, `bollinger`, `atr`, `volume_zscore`, `support_resistance`, SMA/EMA | `plugins/features/<name>/` |
| `indicators.py` `label_bollinger`, `label_rsi`, `label_macd`, `label_vs`, `label_regime`, `label_volume`, `label_volatility` | `plugins/features/signal_labels/` |
| `quant/montecarlo.py` (`simulate`, `sigma_per_bar`, `sigma_horizon_per_step`) | `plugins/forecasters/monte_carlo_gbm/` (σ helpers to `core/stats.py`) — port `test_montecarlo.py` |
| `quant/montecarlo.py` `weighted_score` | `plugins/aggregators/weighted_mean/` |
| `evaluation/baselines.py` `analytic_forecast`, `label_score` | `plugins/forecasters/analytic_gbm/`, `plugins/forecasters/quant_only/` — port `test_p5_backtest::test_analytic_forecast_matches_monte_carlo` |
| — (old `Momentum`, `SmaCross`, `RandomStrategy` are trading strategies, ✗) | `plugins/forecasters/{random_walk,momentum,sma_trend}/` — **new code** (§2 D1) |
| `evaluation/metrics.py` (forecast quality: `hit_rate`, `brier`, `log_loss`, `pinball`, `band_coverage`, `reliability`), `core/scoreboard.py` (`mape`, per-agent leaderboard) | `plugins/metrics/*` — port `test_p5_metrics::test_prediction_quality`; pinball and coverage in return units, as in `report.prediction_quality` |
| `evaluation/stats.py` (`Metric`, `wilson_ci`, `block_bootstrap`, `bootstrap_diff`, `non_overlapping`, `effective_n`, `percentile_rank`, `multiple_comparisons_note`) | `core/stats.py` — port the stats tests of `test_p5_metrics.py` |
| `evaluation/calibration.py` | `evaluation/calibration.py` — port the P7 calibration tests (DB readers rewritten) |
| `evaluation/metrics.py` trading metrics (Sharpe, Sortino, drawdown, expectancy …) | **not in v1** |

### Agents and prompts
| Old | New |
|---|---|
| `agents/base.py` (`render`, `load_prompt`, `focus_for`, `method_context`, `Context`, `BaseAgent`, `to_report`) | `core/agents.py` (YAML agent runner) |
| `agents/business.py`, `technical.py`, `valuation.py`, `macro.py`, `psychology.py` | `plugins/agents/<id>/agent.yaml` — copy `tools` maps, `role`, `uses_search`, `uses_news_brief` exactly |
| `agents/news_researcher.py` | `plugins/agents/news_researcher/` + stage `news` (modes `search`/`tool`/`web`), analyst model, `max_turns 3` (§2 D3) |
| `agents/debate.py` (Bull opens → Bear rebuts → Bull replies; 150/150/80 words; `reports_digest`, `clip_words`) | stage `debate` + agents `bull`, `bear`; judge model, analyst thinking (§2 D2) |
| `agents/judge.py` | stage `judge` + agent `judge` (adjustment capped ±0.2) |
| `agents/reviewer.py` | **postponed** (§2 D6) |
| `agents/prompts/v2/_analyst.md`, `news_researcher.md`, `bull.md`, `bear.md`, `bull_reply.md`, `judge.md` | `prompts/templates/<name>/v1.md` (verbatim port first, then the changes in §2 D4) |
| `agents/prompts/v2/<agent>.md` (`## stock / crypto / gold`) | `plugins/agents/<agent>/focus/v1.md` |
| `agents/prompts/v1/*` (Arena), `agents/prompts/v2/reviewer.md` | **not ported** |
| `methods/`, `knowledge/`, `theses/` (empty) | `plugins/methods/` (empty); knowledge → future source plugin |

### Evaluation, API, UI, scripts
| Old | New |
|---|---|
| `core/scoreboard.py` (`evaluate_due`, `actual_price`, `metrics`) | `evaluation/evaluator.py` — scores primary + baselines |
| `evaluation/report.py`, `ablation.py` | `evaluation/report.py` (forecast-quality sections only), ablation from stored reports |
| `evaluation/backtest.py` | ✗ as a trading engine; a **new** forecast backtester for baselines/`quant_only` reuses its `PointInTimeView` lookahead guard and speed target |
| `evaluation/llm_backtest.py` | deferred until after P5 (contamination rules and `cutoff_for` are ported in P1/P4) |
| `api/main.py`, `runs.py` (RunManager), `mock_runner.py`, `routes/{runs,market,models,scoreboard}.py`, `routes/pro/{evaluation,backtests}.py` | `api/` (P5) — port `api/tests/test_api.py` parts that apply |
| `web/src/pro/ui.tsx`, `pro/charts.tsx`, `pro/pages/Lab.tsx`, `components/ForecastChart.tsx`, `Sparkline.tsx`, `TickerSearch.tsx`, `ModelPicker.tsx`, `ModeHorizon.tsx`, `BudgetMeter.tsx`, `ProgressRail.tsx`, `DebateThread.tsx`, `AgentDrawer.tsx`, `lib/{api,format,types,ticker}.ts`, `hooks/useRunStream.ts`, `web/e2e/{mobile,shot,chart}.mjs` | `web/` starting points (Desk style, P5) |
| `scripts/test_lmstudio.py`, `eval_local_llm.py` (translate Thai text to English), `dev.ps1`, `run_agents.py` | `scripts/` / `cli.py` |
| `data/oracle.db` | legacy import of all 27 predictions (§2 D10) |

### Not migrated in v1
`trading/*` (except `calendar.py`), `api/routes/pro/{signals,risk,ledger,scheduler,settings}.py`, `api/pro_state.py`, `core/pro_settings.py`, `core/worlds.py`, `core/autoscalp.py`, `agents/reviewer.py`, `scripts/{auto_scalp,pro_demo,ui_smoke}.py`, the Arena UI (`Stage`, `Podium`, `TugOfWar`, `VerdictReveal`, `ShareCard`, `DuelLane` …, `lib/sound.ts`, `lib/cast.ts`), Desk trading pages, Streamlit `app.py`, `tests/{test_app,test_autoscalp}.py`, `tests/pro/{test_p2_signals,test_p3_risk,test_p6_scheduler}.py`, `api/tests/test_worlds.py`, `data/pro_demo/` (synthetic, never imported), `docs/*.png`, the old `.env`.

## 2. Decisions (recorded 2026-11-28, after the P0 review)

Each item is **kept** (same as Funny Oracle) or a **change** (deliberate, gets its own commit and is noted in the commit message).

| # | Decision | Type | Reason |
|---|---|---|---|
| D1 | **Baseline forecasters are new code.** Each produces a `Forecast` through the analytic GBM with the run's σ and steps:<br>• `random_walk`: no tilt (median = price now).<br>• `momentum`: median log return = sign(lookback return) × `tilt` × σ_horizon.<br>• `sma_trend`: median log return = sign(SMA50 − SMA200) × `tilt` × σ_horizon.<br>• σ_horizon = σ_step·√steps. A zero sign means no tilt.<br>**`tilt = 0.25`, unit: fraction of horizon σ** (applied directly, independent of the LLM path's λ). **`confidence = 0.6`** (the old `QuantOnly` value).<br>Both are set in `config/settings.yaml` (`baselines:`) before any evaluation and may not be tuned afterwards; changing either is a new experiment.<br>`momentum.lookback`: swing 63 bars; **scalp = horizon length in bars** (the run's `steps`).<br>Swing runs `random_walk, momentum, sma_trend, quant_only`; **scalp runs `random_walk` and `momentum` only**. | change | The old baselines are trading strategies (stops, broker), so there is nothing to port. A fixed, pre-registered size and confidence keep the baselines dumb and stop them being tuned on outcomes. SMA200 and the label score are not meaningful on 1–15 m bars; a horizon-length lookback matches momentum to the forecast window |
| D2 | **Debate thinking stays low:** bull/bear use the judge *model* with the analyst thinking level; the judge itself keeps medium. | kept | Same as `run_debate(…, config.ANALYST_THINKING)`, so ported debate tests and costs stay comparable |
| D3 | **No `helper` role in v1.** News Researcher uses the analyst model (as before). Only `analyst` and `judge` roles. | kept | Matches old behaviour; the reviewer, the other helper user, is postponed (D6) |
| D4 | **Prompts use tool numbers only.**<br>• Derived numbers the prompts asked the LLM to compute become feature plugins: `pct_to_target`, `dcf_sanity`, `nvt_proxy`, `mvrv_proxy`, `real_yield_change`, `dxy_change`, `vix_zone`, `data_age`, `score_dispersion`, plus `horizon_end`/`since_date` in the prompt context.<br>• Clauses that need data no tool provides are reworded out: sector-relative valuation, crypto–Nasdaq correlation, policy-rate trend beyond FEDFUNDS, rate-cut expectations, "improving/deteriorating" business momentum, risk "regime".<br>• **Known limitation:** `real_yield_change` and `dxy_change` use `get_macro`'s fixed ~1-month change (`DFII10.chg_1m`, `DXY.chg_1m_pct`), not a window matched to the run horizon. The `get_macro` payload stays unchanged. A horizon-matched version would be a new feature plugin, and therefore a new experiment.<br>• The witty judge headline, `no_trade_reason` and the hard-coded "five analyst reports" are removed.<br>• Done as Sextant `v2` prompt files after the `v1` verbatim port is verified. | change | CLAUDE.md rule 4. LOCAL_LLM.md: thinking-off models fail arithmetic, and the model invents numbers when no tool has them. Full list: `docs/old_inventory.md` §5 |
| D5 | **Data-quality flags are flags only:** they are stored on the run and shown in the UI, with no confidence change and no abort. They run for every run (old: v2/Pro only). | change | The old effect (force FLAT) belonged to the Signal Engine, which is out of scope. Changing confidence would be an untested new rule |
| D6 | **Reviewer postponed** (not in P0–P5). | change | The old reviewer is built around closed paper trades; a forecast post-mortem is a new prompt with new inputs (`forecast_outcome` feature) |
| D7 | **`bootstrap_samples`: one value, 1000**, configurable in `config/settings.yaml`, used for every bootstrap (overall, buckets, per-model, ablation), and stored with each metric/report (provenance). Ported tests that relied on `N_BOOT = 2000` pass `n_boot` explicitly. | change | Old code mixed 2000/1000/500/300; one stored value makes reports reproducible and comparable |
| D8 | **`MODEL_CUTOFFS` env override kept**: JSON in `.env` overrides `cutoff:` in `config/models.yaml`. Every applied override is logged, and the effective cutoff goes into the experiment config. | kept | Tested in `test_p1_foundation::test_model_cutoffs_env_override`; logging plus hashing stops a silent override from changing contamination labels |
| D9 | **Per-provider default models only for providers used in v1:** `gemini` (all roles = `gemini-3.5-flash-lite`) and `openai_compat`/local (all roles = `local:${LOCAL_MODEL}`). `claude` stays selectable per run but has no defaults (the user must pick a model). One provider per run stays enforced. | kept (gemini, local) / change (claude defaults dropped) | Only flash-lite, 3.8-flash and local bonsai appear in the old runs; untested defaults would be guesses |
| D10 | **Legacy import of all 27 old predictions** into experiment `legacy-funny-oracle`, tagged `legacy`, read-only, and **excluded from headline stats** (shown only on demand). Pending ones are evaluated normally. | change | Keeps the history and the 21 pending forecasts without mixing v1 prompts, the Arena schema and old configs into Sextant results |
| D11 | **Licence: MIT** (same as Funny Oracle); keep the Funny Oracle copyright notice for ported code. | kept | The ported code is MIT and has the same author |

## 3. Checkpoints

| # | Task | Done when |
|---|---|---|
| **P0** | Inventory the old repo (read-only): `docs/old_inventory.md`. | ✅ committed (`8a7e0f2`, `f979090`); decisions recorded in §2. |
| **P1** ✅ | **Core scaffold.**<br>• `pyproject.toml` (+ `live` marker), `LICENSE`.<br>• `core/contracts.py`, `core/registry.py`, `core/store.py`, `core/stats.py`, `core/calendar.py`, `core/asset.py`, `core/experiments.py`, `core/events.py`.<br>• `tests/contracts/`, `templates/`.<br>• §4 P1 fixes to `config/`, `pipelines/`, `templates/`. | `pytest -q` green; an empty plugin tree loads 0 plugins and the real `plugins/` loads exactly 1 (`data_quality`, needed by the ported data-quality tests); a broken template plugin is rejected with a clear reason; config drafts validate against schemas; ported stats, calendar, experiment-hash, cutoff-override and data-quality tests green. |
| **P2** ✅ | **Sources + features + baselines + baseline backtest.**<br>• All 9 tools as source plugins with provenance; `mcp_server/server.py`; recorded fixtures.<br>• Features incl. `signal_labels`.<br>• `monte_carlo_gbm`, `analytic_gbm`, `quant_only`, `random_walk`, `momentum`, `sma_trend`, `weighted_mean`; forecast-quality metrics.<br>• New forecast backtester for baselines with the lookahead guard.<br>• D4 feature plugins (`pct_to_target`, `dcf_sanity`, `nvt_proxy`, …).<br>• §4 P2 fixes. | Ported `test_mcp_tools.py` (offline) + `test_web_tools.py` + `test_montecarlo.py` + metric tests green; `get_indicators` output equals the old `compute_all` on fixtures; same seed → same Monte Carlo output as Funny Oracle; baseline backtest of 3 years × 3 assets × 1,000 random runs < 60 s with a passing no-lookahead/leak-detector test; the MCP server lists and calls tools over stdio, launched by the `config/mcp_servers.yaml` command and by script path from any directory (`claude mcp add sextant-data -- <repo>\.venv\Scripts\python.exe <repo>\mcp_server\server.py` (script path: `python -m` only resolves when started from the repo root)). |
| **P3** ✅ | **LLM path up to `python cli.py run NVDA swing 1M --mock`.**<br>• LLM gateway + providers + mock, tools stack + snapshots, cost + budget guard.<br>• Agents/prompts (v1 verbatim, then the D4 v2 rewording), checks `score_direction_consistency`, `unverified_numbers`, `data_quality`.<br>• Pipeline runner + built-in stages, `record`, `cli.py`. | Ported `test_llm.py`, `test_local_llm.py`, `test_mcp_client.py`, `test_cost.py`, `test_events.py`, `test_orchestrator.py` green; every agent returns a valid report in mock mode for stock, crypto and gold; rendered v1 prompts equal the old v2 prompts; a planted inconsistent report is flagged; the mock run persists snapshots, features, reports, aggregate, debate, judge, primary + baseline forecasts under one experiment; changing any param/prompt/plugin version gives a new experiment.<br>**Graham test:** `plugins/features/graham_number/`, `plugins/methods/graham.md`, reference in `valuation/agent.yaml`, a new focus version — with **zero changes under `core/`** (if impossible, add a generic extension point first and record why); Graham disabled by default afterwards. |
| **P4** ✅ | **Forward evaluation + at most 5 real runs.**<br>• `evaluation/evaluator.py` (primary + baselines), report (forecast quality, CIs, min-n, D7), calibration (walk-forward, inactive below n = 50), ablation.<br>• Legacy import (D10).<br>• ≤ 5 paid runs (one swing per asset type, one scalp; cost stated first), plus a local overnight batch if LM Studio is reachable and the user asks.<br>• README setup/run/"add a plugin". | Ported metric/calibration/ablation tests green; due forecasts evaluated; legacy rows in their own experiment and absent from headline stats; real runs recorded with cost; `PROGRESS.md` updated. |
| **P5** ✅ | **Optional: API + UI.**<br>• API: runs + SSE + MockRunner + registry/plugins/prompts/pipelines/connectors/snapshots/evaluation/experiments routes.<br>• Web UI (ARCHITECTURE §9). | `pytest api/tests` green; `curl -N /api/runs/<id>/events` streams a full mock run; `npm run build` OK; headless smoke: every page renders on mock data with 0 console errors; a prompt edit creates a new version and a new experiment; provenance click-through works. |

Old → new: S0 → P0; S1 → P1; S2 + S3 + the baseline part of S7 → P2; S4 + S5 + S6 → P3; S7 (forward evaluation, legacy) + S10 → P4; S8 + S9 → P5. LLM backtests (old S7) are deferred until after P5.

Rules:
- Mock LLM until P4.
- Keep the old commit granularity: **one commit per old S step** inside each P. For example, P2 = commit "S2 sources", commit "S3 algorithms", commit "baseline backtest"; P3 = S4, S5, S6.
- Behaviour changes from §2 go in their own commits.
- `pytest -q` before every commit.
- Never modify the old repo.

## 4. Draft fixes (from `docs/old_inventory.md` §6)

### P1
**`config/models.yaml`**
- [x] Price lookup by **prefix** (suffixed ids, `local:`), not only the `local:*` glob.
- [x] Per-provider defaults for `gemini` and `local` only; one provider per run (D9).
- [x] Remove the `helper` role (D3).
- [x] Add `thinking.debate: low` (D2) and fix the comment "judge … also used by bull / bear" to say model only.
- [x] Add Claude web search `max_uses: 3`.
- [x] Move `max_concurrent_runs` to `settings.yaml`.
- [x] Rule for unknown model ids (old `provider_for`: `claude*` → claude, `local:` → local, else gemini).
- [x] `MODEL_CUTOFFS` env override with logging (D8).

**`config/settings.yaml`**
- [x] `evaluation.bootstrap_samples: 1000` used for every bootstrap (D7).
- [x] Add forecast params: `lambda 0.5`, `mc_paths 10000`, `fan_points 100`, seed policy (seed stored per run — `runs.seed`).
- [x] Add `max_turns`: News Researcher 3, debate/judge 1 — placed in `pipelines/*.yaml` (the single source of truth for per-stage limits).
- [x] Add data-quality thresholds: daily max age 4 d stock/gold, 2 d crypto; intraday 3 × step; missing bars 10 % crypto, gaps 5 d / 15 d; zero volume over the last 3 bars — placed in the `data_quality` plugin's `params_schema` (plugins own their thresholds; they enter the hash as resolved params).
- [x] Add evaluation wait rules (≥ 1 d after a daily target, ≤ 4 d data lag).
- [x] Add point-in-time windows (`10y` → last 253 bars; tools `tail(400)` / default `3mo`).
- [x] Choose **one** source of truth for `max_turns`/`timeout_s` (settings vs pipeline) and remove the duplicate — pipelines; `settings.yaml` `agents:` removed.

**`config/mcp_servers.yaml`**
- [x] Resolve `python` to the running interpreter (`sys.executable`), not PATH.
- [x] Add `cwd` (repo root), `read_timeout_s: 60`, env passthrough (`SEXTANT_DB`).

**`pipelines/*.yaml`**
- [x] Baselines per D1: swing `[random_walk, momentum, sma_trend, quant_only]`, scalp `[random_walk, momentum]`; update ARCHITECTURE §5's example in P1, since it disagrees.
- [x] `forecast.params` explicit (`lambda`, `paths`, `seed`) — in `settings.yaml` `forecast:` (one place, shared by monte_carlo_gbm, analytic_gbm, quant_only and ablation); pipelines name the plugins.
- [x] Debate `thinking: low` (or role reference).
- [x] Mark required stages (`resolve_asset`, `budget_check`, `price_and_sigma` fatal; others degrade).
- [x] `data_quality` documented as flag-only (D5).

**`templates/`**
- [x] Every template gets a `tests/` folder with a passing example test.
- [x] Add templates for `stage`, `forecaster`, `aggregator`, `metric`, `check`.
- [x] Source template: the core runner builds the old envelope `{"as_of", "data"}` (`as_of` top level, also on errors, with provenance); `tool.py` returns data + provenance only.
- [x] Typed params consistent with `core/contracts.py` (source and feature) — `params` is a dict already validated by core against `input_schema` / `params_schema` with defaults applied; every param must have a default.
- [x] Feature template: threshold as a param; use the shared rounding helper (old `_r`: ≥ 1000 → 2 dp, else 4 dp); add `requires_env`.
- [x] Agent template: `display_name`, optional `thinking` override, documented `max_turns` overrides.
- [x] Method template: `name`, `description` in front matter.

### P2
- [x] Baseline plugins read `tilt` (fraction of horizon σ), `confidence` and `momentum.lookback` (swing 63, scalp = horizon steps) from `config/settings.yaml` `baselines:` (D1) — as plugin param defaults, with tests asserting they equal `settings.yaml`.
- [x] Source manifests: `payload_max_bytes` (default 2048) and the 60-byte envelope margin — plugins trim to `max_tool_bytes − envelope_margin_bytes` (settings); the runner only warns above `payload_max_bytes` + 256.
- [x] Rename the HTTP User-Agent from `funny-oracle/0.1` to a generic Sextant UA (behaviour change, harmless) — browser-style prefix, because FRED's public CSV endpoint stalls for non-browser UAs (`f0f4350`).
- [x] Record offline fixtures for all 9 sources before porting `test_mcp_tools.py`; live tests behind `-m live` — 22 fixtures, one live fetch per source (`scripts/record_fixtures.py`).
- [x] `compute_all_v1` layout and rounding byte-identical to the old `get_indicators` output — 7 golden cases (`scripts/golden_from_funny_oracle.py`).
