# Funny Oracle → Sextant: inventory of the old repo (checkpoint S0)

- Old repo (read-only): `D:\funny-price-prediction-project`, inspected 2026-11-28 with read-only commands only (`git log/branch/ls-files/ls-remote`, file reads, SQLite opened `mode=ro&immutable=1`). Nothing in it was modified, fetched or checked out.
- To compare it with GitHub, `github.com/Dollar-P/funny-oracle` was cloned into a scratch directory outside both repos.
- Line counts are `wc -l` of the local working tree.
- I did not run the old test suite: pytest would write `.pytest_cache`/`__pycache__` into the old repo. Test counts are static `def test_` counts. The 359 in MIGRATION.md includes parametrised cases.

Contents:
1. [Snapshot: local copy vs MIGRATION.md](#1-snapshot-local-copy-vs-migrationmd)
2. [File inventory](#2-file-inventory)
3. [Differences vs MIGRATION.md §1](#3-differences-vs-migrationmd-1)
4. [`data/oracle.db` and other local-only data](#4-dataoracledb-and-other-local-only-data)
5. [Arithmetic and derived numbers left to the LLM in v2 prompts](#5-arithmetic-and-derived-numbers-left-to-the-llm-in-v2-prompts)
6. [Sextant drafts checked against old config.py and code](#6-sextant-drafts-checked-against-old-configpy-and-code)

---

## 1. Snapshot: local copy vs MIGRATION.md

| | Local copy | MIGRATION.md says |
|---|---|---|
| `main` HEAD | `4bfb158` (2026-11-20 12:12 +07, "docs: PROGRESS — Pro merged into main") | `52aa69f` |
| GitHub `main` (`git ls-remote`) | `52aa69f` = `4bfb158` + `cc3a6d8` "rewrite README with architecture" + `52aa69f` "Restore 'Screenshots' section in README" | `52aa69f` |
| Code difference local ↔ GitHub | **README.md only** (590+/232−). Every other file is identical. The local `origin/main` ref is stale (never fetched after the two README commits). | — |
| Tracked files | 289 | 289 |
| Uncommitted changes | none (`git status` clean, no stash) | "may have uncommitted work" — there is none |
| `pro` branch | `977fea8`, **already merged into `main`** by `6a85896` "Merge pro: Funny Oracle Pro (The Desk)". 0 commits ahead of main. | "the `pro` branch was never pushed" — true for the branch *ref*, but all of its code is on GitHub `main` |
| `local-llm` branch | `71e763c`, merged into main, 0 commits ahead, not on GitHub | not mentioned |
| `backup/pre-rewrite` branch | `2024e46`, **unrelated history** (no merge base with main): the 23 commits of the original Arena build (Checkpoints 1–9, R1–R8, GitHub prep) from before history was rewritten. Not on GitHub. Nothing in it needs porting: the same code exists in rewritten form on main. | not mentioned |
| Tags | `pre-pro-merge` (local and on GitHub) | not mentioned |
| Local-only, git-ignored | `.env` (not read), `data/oracle.db`, `data/oracle.db.bak-20261120`, `data/pro_demo/` (synthetic demo DB + bars + report), `logs/` (4 small logs), `.venv/`, `.hypothesis/`, `web/node_modules`, `web/dist` | `data/oracle.db` |

**Conclusion:** for code, local `main` = GitHub `main` @ `52aa69f` minus a README rewrite. The only things that exist only locally are data files and three branch refs that carry nothing new.

---

## 2. File inventory

Targets refer to ARCHITECTURE.md §11. "Tests to port" lists the old test files (or the parts of them) that must pass in the new layout. Marks: **✗** = not migrated in v1 · **new** = there is no old code to port, so it has to be written. Old tests: `tests/` 137 functions, `tests/pro/` 122, `api/tests/` 49.

### 2.1 Configuration, entry points, docs

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `config.py` | 262 | Loads `.env`. Holds DB path, API keys, provider/model per role from env (`ANALYST_MODEL`, `JUDGE_MODEL`, `SCALP_MODEL`, `CLAUDE_*`), thinking levels, concurrency, timeouts, local-LLM settings, `PRICES`, budget, horizons, weights, σ settings, λ, MC paths, judge cap, Pro settings (prompt version, temperature, cutoffs, costs, signal, risk) | `config/models.yaml`, `config/settings.yaml`, `pipelines/*.yaml`, `.env`; Pro trading parts ✗ | `test_p1_foundation::test_model_cutoffs_env_override` (if the env override is kept) |
| `orchestrator.py` | 396 | One prediction end to end: validate, classify, budget guard, σ (per-bar or horizon-scale for scalp; point-in-time truncation for `as_of`), data quality (v2 only), search-mode choice, News Researcher, analysts in parallel with timeout/GPU slots, weighted score, debate (swing only), judge, Monte Carlo, save, events. Also a CLI `main()` | `core/pipeline.py` + `core/stages/*` + `pipelines/*.yaml`; CLI → `cli.py` | `tests/test_orchestrator.py` (12), `tests/test_events.py` (15), `test_p1_foundation` run tests (5), `test_p7_backtest_llm::test_orchestrator_backtest_mode_uses_only_point_in_time_data` |
| `app.py` | 385 | Streamlit UI (first UI) | ✗ | `tests/test_app.py` ✗, `scripts/ui_smoke.py` ✗ |
| `requirements.txt` | 18 | Python deps (streamlit, yfinance, pandas, numpy, plotly, mcp 2.x, google-genai, pydantic, httpx, dotenv, pytest, anthropic, fastapi, uvicorn, sse-starlette, trafilatura, pandas_market_calendars, hypothesis) | `pyproject.toml` (S1); drop streamlit/plotly; `hypothesis` only if the property tests are ported | — |
| `pytest.ini` | 3 | `testpaths = tests api/tests` | `pyproject.toml` `[tool.pytest]` + a `live` marker | — |
| `.env.example` | 46 | Env template | `.env.example` (exists) | — |
| `LICENSE` | 21 | MIT | the ported code stays under MIT; Sextant needs its own LICENSE (open question) | — |
| `ARCHITECTURE.md`, `PRO.md`, `REDESIGN.md`, `PROGRESS.md`, `LOCAL_LLM.md`, `README.md`, `docs/pro-plan.md`, `docs/progress-arena.md` | 443/354/300/328/99/313/270/254 | Design docs and history | reference only; LOCAL_LLM.md is already carried over | — |
| `docs/pro/reports/2026-11-20-report-1.{json,md}` | 8109/37 | First evaluation report (0 evaluated LLM forecasts) | reference only | — |
| `docs/*.png`, `web/public/*` | — | Screenshots, icons | ✗ | — |

### 2.2 Core

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `core/schemas.py` | 234 | Pydantic: `ToolCall`, `AgentOutput`/`AgentOutputPro`, `ScenarioProbs.normalized`, `KeyLevels`, `Catalyst`, `AgentReport`, `NewsBrief`, `DebateOutput`/`DebateArgument`, `VerdictOutput`/`Verdict`/`VerdictPro`, `to_verdict`, `*Strict` variants + `STRICT_SCHEMAS`, `Forecast`, `Prediction`; `_HidesProDefaults` | `core/contracts.py` (Pro variants only; drop `_HidesProDefaults`; add `extras`, `flags`, versions) | `test_p1_foundation::test_pro_schemas_have_new_fields_required`; strict-schema parts of `test_local_llm.py` |
| `core/llm.py` | 836 | `LLM` façade (`run_agent`, `supports` probe cache, budget per call), JSON extraction/repair (`extract_json`, `_unescaped_variants`, `fix_json_prompt`), `strict_schema`, `GeminiBackend` (retry 429/5xx, search grounding, thinking level, search-query accounting), `ClaudeBackend` (web search tool `max_uses: 3`, `max_tokens` 16000/4000), `OpenAICompatBackend` (thinking policy, `reasoning_effort: "none"`, `<think>` split, validation retries, GPU slots) | `core/llm/gateway.py`, `providers/{gemini,claude,openai_compat}.py`, `mock.py` | `tests/test_llm.py` (28), `tests/test_local_llm.py` (16) |
| `core/mcp_client.py` | 100 | `MarketDataClient` (stdio or in-process), `ToolSpec`, `_parse_result`; `call` never raises | `core/tools.py` | `tests/test_mcp_client.py` (2; spawns the stdio server and hits the network) |
| `core/snapshots.py` | 58 | `tool_snapshots` save/load (zlib), `SnapshotExecutor` (Pro, non-backtest only) | `core/tools.py` (always on) + `core/store.py` | none of its own; covered via the P7/P1 runs |
| `core/cost.py` | 247 | `price_for` (prefix match, date ranges, pessimistic fallback), `cost_usd` (thinking billed as output), `record`, tracked vs estimated-actual (free monthly Gemini searches), `spend_summary`, `BudgetGuard` (estimate = avg of last 10 × 1.25, default scaled by price vs reference; local = 0) | `core/cost.py` (prices from `config/models.yaml`) | `tests/test_cost.py` (6), budget tests in `test_llm.py`, `test_events.py::test_budget_estimate_per_model` |
| `core/experiments.py` | 50 | `canonical` JSON, `config_hash` = sha256[:16], `get_or_create` | `core/experiments.py` | `test_p1_foundation::test_experiments_hash_and_idempotence` |
| `core/events.py` | 55 | `EventSink`, `EVENT_TYPES`, `STAGES`, `NULL_SINK` | `core/events.py` (`quant` → `forecast`, add `feature_done`, `check_flag`) | `tests/test_events.py` |
| `core/db.py` | 160 | SQLite schema (Arena + Pro tables), additive migrations, backfill | `core/store.py` (new schema, ARCHITECTURE §7) | `test_p1_foundation::test_migration_is_additive` (only as a pattern; the schema is new) |
| `core/cache.py` | 35 | SQLite TTL cache; errors are not cached | `core/store.py` `cache` table + `core/data/` | indirectly via the source tests |
| `core/asset.py` | 47 | `normalize`, `classify`, `coingecko_id`, aliases | `core/asset.py` + stage `resolve_asset` | no dedicated test (classification is asserted in `test_mcp_tools.py`). **New** unit test needed |
| `core/data_quality.py` | 64 | Flags `no_data`, `stale`, `missing_bars`, `zero_volume` | `plugins/checks/data_quality/` + stage `data_quality` | `test_p1_foundation::test_data_quality_flags` |
| `core/scoreboard.py` | 171 | `save`, `load`, `recent`, `_actual_from_bars`, `actual_price` (daily wait/tolerance rules, intraday fallbacks), `evaluate_due`, `metrics` (hit rate, coverage, **MAPE**, per-agent leaderboard) | `evaluation/evaluator.py`; MAPE → `plugins/metrics/mape`; leaderboard → `per_agent_accuracy` | `test_orchestrator::test_evaluation_and_metrics`, `::test_actual_from_bars` |
| `core/seeds.py` | 81 | Export/load demo predictions to/from `data/seeds.json` | `tests/fixtures/` + `core/llm/mock.py` | `tests/test_seeds.py` (6) — adapt |
| `core/worlds.py` | 42 | Arena vs Pro SQL filters | ✗ (no worlds) | `api/tests/test_worlds.py` ✗ |
| `core/pro_settings.py` | 109 | Desk settings, watchlist, experiment keys | ✗ | ✗ |
| `core/autoscalp.py` | 61 | Auto-Scalp loop state | ✗ | `tests/test_autoscalp.py` ✗ |

### 2.3 Sources (`mcp_server/`)

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `mcp_server/server.py` | 238 | MCPServer `market-data-mcp`; `safe_tool` envelope `{"as_of", "data"}` / `{"as_of", "error", "data": null}`; tools `get_price_history` (+ `price_history_payload`, trims bars to fit 2048−60 bytes), `get_indicators`, `get_fundamentals`, `get_macro`, `get_news` (trims items), `get_sentiment` (proxies SPY/BTC-USD/GC=F; computes 52w distances, 1M/3M returns, pct vs SMA50, RSI, VIX + 3m avg, F&G), `get_onchain_lite`, `web_search`, `fetch_url`; `TOOLS` dict | one plugin per tool under `plugins/sources/`; `mcp_server/server.py` exposes them; envelope/trim logic → the core source runner | `tests/test_mcp_tools.py` (22, **live network**) |
| `mcp_server/data_sources.py` | 317 | `fetch_ohlcv` (yfinance, cached), `fetch_fundamentals` (field map), `fetch_news`, `fetch_fred_series` (API or public CSV), `fetch_macro` (FEDFUNDS, DGS10, DFII10, T10Y2Y + `chg_1m`, CPI YoY with interpolation, DXY/VIX + `chg_1m_pct`, `curve_state`), `fetch_fear_greed`, `fetch_onchain_lite` (CoinGecko); `_num` rounding; UA `funny-oracle/0.1` | `core/data/` shared fetchers (UA → Sextant) | via `test_mcp_tools.py` |
| `mcp_server/indicators.py` | 210 | `rsi`, `macd`, `bollinger`, `atr`, `volume_zscore`, `support_resistance`, `_r`, `compute_all` (layout used by prompts), `label_*` | `plugins/features/<name>/`, `signal_labels`; `compute_all` layout → `get_indicators` bundle `compute_all_v1` | offline label/indicator tests in `test_mcp_tools.py` (parametrised `label_*`, indicator maths) |
| `mcp_server/web_tools.py` | 213 | `web_search` (Bing News RSS → Google News RSS → DuckDuckGo HTML), `_fit` size cap, `assert_public_url`, `fetch_url` (trafilatura, 1,500 chars) | `plugins/sources/web_search/`, `fetch_url/` | `tests/test_web_tools.py` (12, mocked) |

### 2.4 Algorithms and evaluation

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `quant/montecarlo.py` | 93 | `weighted_score`, `sigma_per_bar`, `horizon_returns`, `sigma_horizon_per_step`, `simulate` (GBM without the Itô term, λ, 10k paths, fan ≤ 100 points) | `plugins/forecasters/monte_carlo_gbm/`, `plugins/aggregators/weighted_mean/`, σ helpers → `core/stats.py` | `tests/test_montecarlo.py` (12) |
| `evaluation/baselines.py` | 165 | **Trading strategies**, not forecasters: `Momentum(63)`, `SmaCross` (50/200), `RandomStrategy` return `Decision`s with stops (via `trading.signals`, `trading.costs`, `evaluation.backtest`). Also `LABEL_SCORES`/`label_score`, `analytic_forecast` (closed form of `simulate`), `QuantOnly` (labels → score → analytic forecast → Signal Engine) | `analytic_forecast` → `plugins/forecasters/analytic_gbm/`; `label_score` → `quant_only` forecaster; `random_walk`, `momentum`, `sma_trend` forecasters are **new** (§3.3) | `test_p5_backtest::test_analytic_forecast_matches_monte_carlo`; the rest of test_p5_backtest is trading ✗ |
| `evaluation/metrics.py` | 156 | Trading metrics (returns, CAGR, vol, Sharpe, Sortino, drawdown, Calmar, win rate, expectancy, profit factor, exposure, turnover, beta, IR) + forecast quality (`hit_rate`, `brier`, `log_loss`, `pinball`, `band_coverage`, `reliability`) | forecast-quality functions → `plugins/metrics/*`; trading ✗ | `test_p5_metrics::test_prediction_quality` |
| `evaluation/stats.py` | 140 | `Metric` (`value, n, lo, hi, sufficient, note`; `to_dict` adds `label`), `metric`, `wilson_ci`, `block_bootstrap` (circular, ⌈n^⅓⌉, `N_BOOT=2000`), `bootstrap_diff`, `non_overlapping`, `effective_n`, `percentile_rank`, `multiple_comparisons_note`, `MIN_N=30` | `core/stats.py` | `test_p5_metrics` stats tests: `wilson_ci_textbook`, `block_bootstrap_*` (2), `bootstrap_diff_paired`, `non_overlapping_and_effective_n`, `percentile_rank_and_metric_labels` |
| `evaluation/calibration.py` | 195 | PAV isotonic with ≤ 20 quantile bins, Platt fallback, `MIN_CAL=50`, `walk_forward`, `evaluated_rows`/`calibrator_for` (read Pro rows from the DB) | `evaluation/calibration.py` (DB readers rewritten for the new store) | `test_p7_backtest_llm`: `pav_textbook`, `isotonic_fit_*`, `calibrator_below_min_n_*`, `walk_forward_never_uses_future_labels`, `desk_calibrator_for_bucket` (adapt) |
| `evaluation/ablation.py` | 53 | Variants from stored predictions: `full`, `team_no_debate`, `single:<agent>`, `drop:<agent>`; recomputed with `analytic_forecast` | `evaluation/report.py` ablation | `test_p7_backtest_llm::test_ablation_variants` |
| `evaluation/report.py` | 432 | `prediction_quality` (non-overlapping hit rate + Wilson; Brier with bootstrap; log loss; pinball **in return units**; coverage; reliability), buckets, per-model, ablation, per-agent, trading performance, baseline backtests, verdicts, markdown | `evaluation/report.py`, forecast-quality sections only | `test_p5_metrics::test_prediction_quality` and report parts of `test_pro_api.py` (adapt) |
| `evaluation/backtest.py` | 453 | Portfolio backtester (brackets, risk, costs), `PointInTimeView` lookahead guard, buy & hold, cash, random ×1000 with workers | ✗ as a trading engine; the lookahead guard pattern and speed target carry over to a **new** forecast backtester | `test_p5_backtest::test_no_lookahead`, `::test_leak_detector_works`, `::test_baselines_over_three_years_run_under_a_minute` → rewrite against the forecast backtester |
| `evaluation/llm_backtest.py` | 199 | `cutoff_for`, `contamination`, `decision_points`, `run_llm_backtest` (cost confirmation, contaminated labels), replay strategy | `evaluation/llm_backtest.py` (drop the trading replay) | `test_p7_backtest_llm`: `contamination_labels`, `backtest_refuses_pre_cutoff_dates`, `..._contaminated_dates_is_labelled...`, `unknown_cutoff_means_nothing_runs`, `paid_model_needs_cost_confirmation`, `decision_points_match_the_engine_schedule` (adapt) |
| `evaluation/pit_executor.py` | 94 | Point-in-time executor: only `get_price_history`/`get_indicators` from bars closed at `as_of`; other tools refused and not listed; anonymisation | `core/tools.py` point-in-time layer | `test_p7_backtest_llm`: `pit_executor_never_returns_a_future_bar`, `pit_executor_refuses_current_data`, `pit_anonymised_payload_hides_ticker_and_dates` |

### 2.5 Agents and prompts

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `agents/base.py` | 152 | `render` (safe format_map), `load_prompt`, `prompt_versions`, `focus_for` (regex on `## <asset>`), `method_context` (`methods/<m>.md`), `Context` (incl. `interval`, `as_of`), `BaseAgent` (system/user prompt; user prompt adds the suggested interval and the shared news brief), `to_report` (clips, merges sources, normalises scenarios) | `core/agents.py` | covered by orchestrator/P1 tests; **new**: prompt renders with no unknown variables |
| `agents/business.py` | 9 | role "business / fundamental"; tools stock `[get_fundamentals, get_news]`, `*` `[get_news]`; search ✓, news brief ✓ | `plugins/agents/business/agent.yaml` | mock run per asset type (new) |
| `agents/technical.py` | 9 | role "technical"; tools `*` `[get_price_history, get_indicators]`; search ✗, brief ✗ | `plugins/agents/technical/` | 〃 |
| `agents/valuation.py` | 11 | role "valuation"; tools stock `[get_fundamentals, get_price_history, get_indicators]`, crypto `[get_onchain_lite, get_indicators, get_price_history]`, gold `[get_macro, get_indicators, get_price_history]` | `plugins/agents/valuation/` | 〃 |
| `agents/macro.py` | 9 | role "macro"; tools `*` `[get_macro, get_news]`; search ✓, brief ✓ | `plugins/agents/macro/` | 〃 |
| `agents/psychology.py` | 9 | role "market psychology / sentiment"; tools `*` `[get_sentiment, get_news, get_price_history]`; search ✓, brief ✓ | `plugins/agents/psychology/` | 〃 |
| `agents/news_researcher.py` | 53 | modes `search`/`tool`/`web`, `max_turns=3`, **uses the analyst model**; links merged from sources, ≤ 8 bullets | `plugins/agents/news_researcher/` + stage `news` | `test_orchestrator::test_no_search_support_uses_news_researcher`, `test_events::test_news_researcher_events` |
| `agents/debate.py` | 67 | `TURNS` (bull 150, bear 150, bull_reply 80), `reports_digest`, `transcript`, `clip_words`; **uses the judge model with `ANALYST_THINKING` (low)** | stage `debate` + agents `bull`, `bear` | covered by `test_orchestrator`/`test_events` |
| `agents/judge.py` | 33 | Clamps adjustment to ±`JUDGE_MAX_ADJ`, confidence to 0..1; v2 → `VerdictPro` | stage `judge` + agent `judge` | `test_orchestrator::test_judge_adjustment_is_capped` |
| `agents/reviewer.py` | 39 | Post-mortem for a **closed paper trade** (trade digest with R multiple, exit reason); model = setting, local, or cheapest Gemini | optional `reviewer` agent; the prompt has to be rewritten for forecasts (§3.4) | P6 reviewer test ✗ (trading); **new** test |
| `agents/prompts/v2/*.md` | 12 files | `_analyst`, `news_researcher`, `bull`, `bear`, `bull_reply`, `judge`, `reviewer` + focus `business`, `technical`, `valuation`, `macro`, `psychology` | `prompts/templates/<name>/v1.md`, `plugins/agents/<id>/focus/v1.md` | `test_p1_foundation::test_v2_prompts_extend_v1` (replace with "rendered prompt equals old v2 minus removed wording") |
| `agents/prompts/v1/*.md` | 11 files | Arena prompts | ✗ | `test_v1_prompts_are_byte_identical_to_main` ✗ |
| `methods/`, `knowledge/`, `theses/` | empty | Extension points | `plugins/methods/` | — |

### 2.6 API

| Old file | Lines | What it does | Sextant target | Tests to port |
|---|---|---|---|---|
| `api/main.py` | 76 | FastAPI app, routers, timers | `api/main.py` | `api/tests/test_api.py` parts |
| `api/runs.py` | 170 | `RunManager`, event buffer, `TooManyRuns` | `api/runs.py` | `test_api.py` RunManager/SSE tests |
| `api/mock_runner.py` | 185 | Replays stored predictions as live event streams | `api/mock_runner.py` | `test_api.py` mock tests |
| `api/events.py` | 128 | Event payload helpers / types for SSE | `core/events.py` | `test_api.py` SSE tests |
| `api/routes/runs.py` | 354 | Predictions, SSE, duels, replays | `api/routes/runs.py` (no duels) | `test_api.py` (runs) |
| `api/routes/market.py` | 152 | Ticker search, quote, history | `api/routes/market.py` | `test_api.py` (market) |
| `api/routes/models.py` | 180 | Models with price, speed tier, search support, per-mode cost estimate, LM Studio reachability | `api/routes/models.py` | `test_api.py` (models) |
| `api/routes/scoreboard.py` | 208 | Arena scoreboard + Auto-Scalp | `api/routes/evaluation.py` (evaluation part only) | partial |
| `api/routes/pro/evaluation.py`, `backtests.py`, `common.py`, `events.py` | 87/137/63/32 | Desk evaluation, backtests, helpers, Desk SSE | `api/routes/evaluation.py`, `backtests.py` | `test_pro_api.py` parts |
| `api/routes/pro/{signals,risk,ledger,scheduler,settings}.py`, `api/pro_state.py` | 103/58/248/36/72/142 | Trading desk | ✗ | ✗ |
| `api/tests/conftest.py` | 106 | Throwaway DB seeded via the mocked pipeline | `api/tests/conftest.py` | — |

### 2.7 Trading (all ✗ in v1; reference for v2 stage plugins)

`trading/signals.py` 218, `risk.py` 261, `broker_paper.py` 325, `ledger.py` 118, `paper_account.py` 200, `costs.py` 53, `desk.py` 345, `scheduler.py` 424, `demo.py` 200. **Exception:** `trading/calendar.py` (137; NYSE via `pandas_market_calendars`, gold Globex hours, `bar_open_time`, `bar_close_time`, `sessions`) → `core/calendar.py`. Port `test_p4_broker::test_calendar_nyse_holidays_weekends_and_dst`, `::test_calendar_gold_and_bar_open_times`, and possibly `::test_decision_after_close_fills_next_session_open` (it uses the broker, so only its calendar assertion can be ported). Trading tests ✗: `test_p2_signals` (19), `test_p3_risk` (15), most of `test_p4_broker` (20), `test_p6_scheduler` (13).

### 2.8 Scripts

| Old file | Lines | What | Target |
|---|---|---|---|
| `scripts/test_lmstudio.py` | 366 | LM Studio probes (chat, JSON, tools, thinking control) | `scripts/` — **docstrings/comments are Thai, so translate to English** |
| `scripts/eval_local_llm.py` | 420 | 17-question local intelligence eval | `scripts/` — Thai text, translate |
| `scripts/dev.ps1` | 18 | Starts API + Vite | `scripts/dev.ps1` |
| `scripts/ui_smoke.py` | 56 | Streamlit smoke test | ✗ (MIGRATION lists it under scripts, but it tests the Streamlit app) |
| `scripts/run_agents.py` | 64 | Run some analysts alone, print reports + cost | `cli.py` subcommand (optional) — not in MIGRATION |
| `scripts/seeds.py` | 47 | CLI for `core/seeds.py` | `tests/fixtures` tooling — not in MIGRATION |
| `scripts/auto_scalp.py`, `scripts/pro_demo.py` | 55/123 | Auto-Scalp loop; synthetic Desk demo | ✗ |

### 2.9 Tests and fixtures

| Old file | Funcs | Port? |
|---|---|---|
| `tests/conftest.py` | — | yes (throwaway DB pattern; env var `ORACLE_DB` → `SEXTANT_DB`) |
| `tests/fakes.py` | — | yes → `tests/fixtures/` (fake MCP executor, scripted fake Gemini with real genai types) |
| `tests/pro/fakes_pro.py`, `helpers.py`, `synth.py` | — | `fakes_pro` (v2 role-aware fakes) and `synth` (synthetic bars with real calendars) yes; `helpers` only the parts that build forecasts |
| `test_llm.py` 28 · `test_local_llm.py` 16 · `test_cost.py` 6 · `test_events.py` 15 · `test_mcp_client.py` 2 · `test_mcp_tools.py` 22 · `test_web_tools.py` 12 · `test_montecarlo.py` 12 · `test_orchestrator.py` 12 · `test_seeds.py` 6 | 131 | yes (S2–S6). Duel/override tests in `test_events.py` (`test_model_override_*`, `test_cross_provider_override_rejected`) apply to per-run model overrides |
| `test_app.py` 4 · `test_autoscalp.py` 2 | 6 | ✗ |
| `test_p1_foundation.py` 13 | | partly: data quality, experiments, cutoffs, schema fields, local-backend run; v1/Arena tests ✗ |
| `test_p5_metrics.py` 12 | | stats + `test_prediction_quality` (7); trading metrics (5) ✗ |
| `test_p5_backtest.py` 11 | | `test_analytic_forecast_matches_monte_carlo`; lookahead + speed tests rewritten for the forecast backtester; the rest ✗ |
| `test_p7_backtest_llm.py` 16 | | almost all (adapt the trading replay parts) |
| `test_p4_broker.py` 23 | | the 2–3 calendar tests |
| `test_p2_signals`, `test_p3_risk`, `test_p6_scheduler` | 47 | ✗ |
| `api/tests/test_api.py` 33 · `test_pro_api.py` 9 · `test_worlds.py` 7 | | test_api: the applicable parts (S8); pro_api: evaluation/backtest parts; worlds ✗ |

### 2.10 Web (`web/`)

| Old file(s) | What | Target |
|---|---|---|
| `web/src/pro/ui.tsx` (218), `pro/charts.tsx` (241), `pro/pages/Lab.tsx` (187) | Desk primitives, charts, evaluation lab | starting points for `web/` (MIGRATION) |
| `components/ForecastChart.tsx` (251), `Sparkline.tsx`, `TickerSearch.tsx`, `lib/api.ts`, `lib/format.ts`, `hooks/useRunStream.ts` | Fan chart, sparkline, ticker search, API client, formatting, SSE hook | starting points (MIGRATION) |
| `lib/types.ts` (333) | TS mirror of `core/schemas.py` + events | **not in MIGRATION**; useful as the starting point for the TS contracts |
| `lib/ticker.ts`, `components/ModelPicker.tsx`, `ModeHorizon.tsx`, `BudgetMeter.tsx`, `ProgressRail.tsx`, `DebateThread.tsx`, `AgentDrawer.tsx`, `Countdown.tsx`, `Toasts.tsx`, `pro/pages/Settings.tsx`, `pro/pages/Overview.tsx`, `state/settings.ts` | Display-only ticker rules, model picker with costs and local Quick/Deep, mode/horizon picker, budget meter, stage rail, debate transcript, agent drawer, countdown, toasts, settings | **not in MIGRATION.** The Forecast page (model per role, think preset, cost estimate), the run rail and the run detail page need these. Port the behaviour and restyle to Desk |
| Arena UI (`Stage`, `Podium`, `TugOfWar`, `VerdictReveal`, `ShareCard`, `ShareButton`, `DuelLane`, `HeadToHead`, `HallParts`, `LiveShow`, `PrizeCards`, `OutOfCoins`, `TickerTape`, `PresetChips`, `SetupPanel`, `TopBar`, `pages/*`, `state/{arena,show}.ts`, `lib/{cast,sound}.ts`, `useTypewriter.ts`), Desk trading pages (`Signals`, `SignalDetail`, `Positions`, `Journal`, `Risk`), `pro/api.ts`, `DeskApp`, `ModeSwitch` | Game UI, duels, trading desk | ✗ (`pro/api.ts` only as a pattern) |
| `web/e2e/*.mjs` (10 files) | Headless checks (chart, mobile width, replay, setup, show, local picker, Desk) | patterns for the S9 smoke test (`mobile.mjs`, `shot.mjs`, `chart.mjs`) |
| `web/package.json`, `vite.config.ts`, `tsconfig.json`, `index.css` | Build setup, Tailwind tokens | `web/` scaffold |

### 2.11 Data

| Old file | What | Target |
|---|---|---|
| `data/seeds.json` (4,422 lines, tracked) | Demo predictions (Arena v1 schema) for mock mode | mock replay fixtures; they need converting to the v2/Sextant shape, or new mock recordings |
| `data/oracle.db` (local only) | See §4 | optional import → experiment `legacy-funny-oracle` |
| `data/pro_demo/` (local only) | **Synthetic** Desk dataset (375 predictions, trades) made by `scripts/pro_demo.py` | ✗ — never import it as evidence |

---

## 3. Differences vs MIGRATION.md §1

### 3.1 Repo state
1. The commit is wrong: local `main` is `4bfb158`, and `52aa69f` exists only on GitHub (2 README commits on top). The code is identical.
2. "The `pro` branch was never pushed": its code **is** on GitHub, because it was merged into main as `6a85896`. Nothing is local-only except the branch refs `pro`, `local-llm` and `backup/pre-rewrite` (unrelated pre-rewrite history), and none of them carries unique code.
3. There is no uncommitted work.

### 3.2 Files missing from the mapping
- Docs: `PRO.md`, `REDESIGN.md`, `PROGRESS.md`, `docs/pro-plan.md`, `docs/progress-arena.md`, `docs/pro/reports/*`, `LICENSE` (MIT: the ported code keeps its notice).
- Build: `requirements.txt`, `pytest.ini`.
- Scripts: `scripts/run_agents.py`, `scripts/seeds.py`, `scripts/auto_scalp.py` (listed as ✗), `scripts/pro_demo.py` (✗).
- API: `api/routes/pro/common.py`, `api/routes/pro/events.py`, `api/tests/conftest.py`, `api/tests/test_pro_api.py`, `api/tests/test_worlds.py`.
- Tests that MIGRATION does not assign: `tests/test_seeds.py`, `tests/test_app.py`, `tests/test_autoscalp.py`, `tests/pro/test_p1_foundation.py` (data quality, experiments, cutoffs, schema tests, which belong with S1/S4/S5), `tests/pro/fakes_pro.py`, `helpers.py`, `synth.py`, `tests/conftest.py`.
- Web: `lib/types.ts`, `lib/ticker.ts`, `ModelPicker`, `ModeHorizon`, `BudgetMeter`, `ProgressRail`, `DebateThread`, `AgentDrawer`, `Countdown`, `Toasts`, `index.css`, `state/settings.ts`, `pro/pages/{Overview,Settings}.tsx`, `web/e2e/*`, build files.
- Trading files that are ✗ but not named in "Not migrated": `trading/costs.py`, `demo.py`, `desk.py`, `ledger.py`, `paper_account.py`, `scheduler.py` (covered by `trading/*`), and `data/pro_demo/`.

### 3.3 Mappings that do not match the code
1. **Baseline forecasters do not exist in the old code.** `evaluation/baselines.py` `Momentum`, `SmaCross` and `RandomStrategy` are *trading strategies*: they return `Decision`s with ATR stops and depend on `trading.signals`, `trading.costs` and the portfolio backtester. Only `analytic_forecast` and `label_score` are forecast code. So `random_walk` (score 0), `momentum` (tilt by sign of the 63-bar return) and `sma_trend` (tilt by SMA50 vs SMA200) are **new** forecasters, and "port, don't reinvent" cannot apply to them. Undefined so far: the tilt size (S = ±1? ±some fixed value?), the confidence, and what these do in **scalp** (63 one-minute bars? not enough bars for SMA200?). The old `random` baseline (random direction ×1000) is also not the same thing as `random_walk` (zero tilt).
2. **The "speed target" and "lookahead guard" tests run against the trading backtester** (`evaluation/backtest.py`, ✗). A forecast-only baseline backtester is new code; `test_p5_backtest` no-lookahead/leak-detector/speed tests must be rewritten for it rather than ported.
3. `evaluation/report.py`, `llm_backtest.py`, `calibration.py` (`evaluated_rows`), `baselines.py` and `pit_executor.py` import `trading.*`, `core.worlds` or `core.pro_settings`. Porting them means cutting those imports out, not just changing import paths.
4. **MAPE** is in `core/scoreboard.py::metrics`, not `evaluation/metrics.py`. **Per-agent accuracy** is in both `scoreboard.metrics` (leaderboard, excludes score 0) and `report._per_agent` (Wilson CI). Pick one definition (they agree: sign(score) vs outcome, score 0 excluded).
5. Pinball and band coverage in `report.prediction_quality` use **return units** (`q/price_now − 1`); `scoreboard.metrics` uses prices. The plugins need a stated unit.
6. `Metric` in `stats.py` is `(value, n, lo, hi, sufficient, note)`, and `to_dict()` derives `label`. CLAUDE.md says `Metric(value, n, lo, hi, label)`.
7. Bootstrap counts: `stats.N_BOOT = 2000` is the default, `report.py` uses 1000 (overall), 500 (buckets) and 300 (per-model, ablation), and `settings.yaml` has a single `bootstrap_samples: 1000`.
8. **News Researcher uses the analyst model** (`models["analyst"]`), and there is no `helper` role in the old code. The reviewer picks "setting / local / cheapest Gemini". The new `helper` role is a behaviour change: fine, but record it as one.
9. **The debate runs on the judge model with `ANALYST_THINKING` (low)**, not judge thinking (medium). `models.yaml` says the judge role "also used by bull / bear" and gives judge `thinking: medium`, so a literal port would change debate thinking from low to medium.
10. Snapshots and data quality ran **only for v2 / Pro runs**, and snapshots never ran in `as_of` mode. Sextant runs both always (MIGRATION says so for snapshots); record it as a behaviour change for data quality too. Old `degraded` only forced FLAT in the Signal Engine. What should `degraded` do in Sextant (lower confidence? flag only? abort)?
11. `reviewer` prompt and code are about **closed paper trades** (exit reason, R multiple, stop/targets). For "post-mortem when a forecast is evaluated" the prompt has to be rewritten, and its inputs have to be computed (see §5).
12. Judge v2 prompt asks for both a **"witty, light-hearted" headline** (base text) and a "plain and factual" one (Desk addendum). MIGRATION mentions removing `no_trade_reason`; the witty line must go too (ARCHITECTURE already says headline = plain factual line).
13. `bull.md`/`bear.md` hard-code **"the five analyst reports"**. That is wrong whenever an agent is absent or a pipeline uses a different agent set. Template the count, or reword.
14. `test_mcp_tools.py` is **live** (yfinance, FRED, alternative.me, CoinGecko), with no recorded fixtures and no `live` marker. MIGRATION's "recorded fixtures offline" means **recording new fixtures** in S2. Only the indicator/label tests are offline. `test_mcp_client.py` spawns the stdio server and calls the network too.
15. The MCP server was registered as `market-data` (`claude mcp add market-data -- <venv python> mcp_server/server.py`, script path with `sys.executable`). Sextant renames it `sextant-data` and uses `python -m` (see §6.3).
16. The `ToolExecutor` envelope the LLM sees is `{"as_of": ..., "data": {...}}` (or `error`). To keep ported prompts unchanged, `SourceResult` must serialise to exactly this envelope (the templates put `as_of` inside `data`; see §6.4).
17. Old config can override knowledge cutoffs via `MODEL_CUTOFFS` JSON in `.env`, and P1 tests that. `models.yaml` has `cutoff:` per model but no env override. Probably fine (UI edits YAML); decide.
18. Provider defaults: old `models_for(mode, provider)` had a **model per role for each provider** (`ANALYST_MODEL`, `CLAUDE_ANALYST_MODEL`, local → `LOCAL_PREFIX+LOCAL_MODEL` for both roles), and **one provider per run** was enforced. `models.yaml` has one Gemini model per role/mode and no per-provider defaults, so "run with Claude" or "run local" has no defaults (§6.1).
19. `scripts/test_lmstudio.py` and `eval_local_llm.py` contain Thai text. Sextant rule: English only, so translate when porting.
20. `data/seeds.json` is in the Arena **v1** schema (no scenario_probs/key_levels/invalidation). It cannot replay v2/Sextant reports as-is.
21. HTTP User-Agent is `funny-oracle/0.1 (educational project)` (`data_sources.py`, `web_tools.py`). Rename it to a generic Sextant UA. This is a behaviour change, but a harmless one.

### 3.4 Behaviour worth recording (correct in MIGRATION, but easy to lose)
- σ: swing = per-bar stdev over `1y` of the horizon interval (`1d`); scalp = per-bar over `5d`, then horizon-scale per `SCALP_SIGMA` with fallback. Point-in-time: `1d` bars over `10y`, keep bars closed at `as_of`, `tail(253)`, ≥ 30 required.
- Active agents = weight > 0 for the mode/asset (scalp drops business/valuation). Scalp `max_turns 3`. Local runs use `LOCAL_MAX_TURNS 4` and `LOCAL_TIMEOUT_S 240` instead of the defaults (local is refused for scalp, so the two overrides never clash).
- Local: GPU semaphore around each agent; the timeout starts when the slot is acquired.
- Judge failure → S_raw, confidence = mean agent confidence; no OK agents → no debate and no judge, confidence 0.
- `target_time = now + minutes` (1M = 30 d, 3M = 91 d); evaluation of daily targets waits ≥ 1 day after the target and up to 4 days of data lag.
- Monte Carlo seed is a run parameter (`seed=None` in live runs → nondeterministic). For "same seed → same output" the seed must be stored per run.
- Temperature: Arena = provider default; Pro = 0.2; the local backend always sends 0.2 when unset.
- Claude: `max_tokens` 16000 for agent turns, 4000 for the format retry; web search tool `max_uses: 3`.
- Pro experiment hash (`experiment 1`, `2df77ab609b4c068`) included trading keys (costs, risk, signal, routing, starting equity). Sextant hashes are not comparable to it.

---

## 4. `data/oracle.db` and other local-only data

`data/oracle.db` (4.9 MB, last write 2026-11-20 12:12 +07). Read with `mode=ro&immutable=1`.

| Table | Rows | Notes |
|---|---|---|
| `predictions` | 27 | 2026-11-19 15:22 → 2026-11-20 05:06 UTC |
| `agent_outputs` | 123 | 0 errors (business 21, valuation 21, technical/macro/psychology 27 each) |
| `llm_usage` | 421 | 43 rows not linked to a prediction ($0.0459: aborted runs and probes) |
| `tool_snapshots` | 69 | from the 6 Pro runs: fundamentals 12, indicators 12, macro 6, news 18, price history 15, sentiment 6 |
| `cache` | 91 | yfinance/FRED/CoinGecko cache (expired) |
| `experiments` | 1 | Pro experiment `2df77ab609b4c068` (v2, temp 0.2, λ 0.5, judge 0.2, weights = config, trading params, routing swing → local bonsai, fallback flash-lite) |
| `signals` | 6 | all `flat` |
| `scheduler_runs` | 6 | all `done` |
| `equity_snapshots` | 1 | starting equity |
| `reports` | 1 | report 1 (2026-11-20) |
| `pro_settings` | 1 | watchlist (NVDA, AAPL, MSFT, …) |
| `orders`, `fills`, `positions`, `risk_events`, `backtests` | 0 | |

**Predictions by source / mode / horizon / prompt version** (evaluated = has `actual_price`):

| source | mode | horizon | prompt | n | evaluated |
|---|---|---|---|---|---|
| auto_scalp | scalp | 15m | v1 | 4 | 4 |
| cli | scalp | 15m | v1 | 2 | 2 |
| cli | swing | 1M | v1 | 4 | 0 |
| manual | swing | 1M | v1 | 2 | 0 |
| web | swing | 1M | v1 | 8 | 0 |
| web | swing | 1W | v1 | 1 | 0 |
| pro | swing | 1M | v2 | 6 | 0 |

- **Tickers:** NVDA 11, BTC-USD 8, GC=F 3, AAPL/AMZN/GOOGL/META/MSFT 1 each.
- **Models (analyst / judge):** flash-lite / flash-lite 14; flash-lite / gemini-3.8-flash 6; gemini-3.8-flash / gemini-3.8-flash 4; `local:prism-ml/bonsai-27b` (quick) 3. Search mode: grounded 18, news_web 3, off 6. Degraded flags on the 6 v2 runs: none.
- **Evaluated:** 6 BTC-USD scalp 15m forecasts (2026-11-19). Direction hits 4/6 (n far below 30, so this is not evidence).
- **Pending:** 21 swing forecasts. One of them is already past its target: #27 NVDA 1W (local bonsai, target 2026-11-27 05:06 UTC). The 1M ones are due 2026-12-19/20. The old app would evaluate them if run; Sextant could do it after a legacy import (S7).
- **Spend (tracked):** $0.8301 ≈ ฿27.39 at 33 THB/USD, over 2026-11-19 15:16 → 2026-11-20 05:06 UTC. By model: flash-lite $0.3867 (259 calls, 7 searches), gemini-3.8-flash $0.4434 (81 calls, 15 searches), local $0 (81 calls). Tokens: 832,566 in / 80,244 out / 21,764 thinking; 22 searches. The estimated-actual cost is lower, since all searches fall inside the free tier.
- **Cost and time per run (average):** scalp flash-lite $0.0081 / 12 s; swing flash-lite $0.027 / 27 s; swing 3.8-flash $0.0895 / 39 s; swing local $0 / 373 s.
- The schema is the old `predictions` + Pro tables (columns incl. `analyst_model`, `judge_model`, `duel_id`, `cost_actual_usd`, `prompt_version`, `experiment_id`). Full reports live in `prediction_json`.

Other local-only data:
- `data/oracle.db.bak-20261120` (11:23): an earlier copy with 26 predictions / 118 agent outputs / 396 usage rows. It is a subset of the live DB.
- `data/pro_demo/pro_demo.db`: **synthetic** (375 predictions 2026-09-06 → 2026-11-20, 224 "evaluated", trades). Generated by `scripts/pro_demo.py` for UI tests, so it is **not real data and must never be imported**.
- `logs/`: auto-scalp and seed run logs (≤ 3 KB each).

---

## 5. Arithmetic and derived numbers left to the LLM in v2 prompts

Every `agents/prompts/v2/*.md` was read, and each claim was checked against what the tools actually return (`mcp_server/server.py`, `data_sources.py`, `indicators.py`).

**Legend:**
- **A** = arithmetic the LLM must do today.
- **D** = a derived number or label with no tool output, so the model infers or invents it.
- **L** = a label from a number the tool already returns (cheap, but removes model judgement).
- **✓** = already computed by a tool. The prompt only needs to name the field.

| # | File / section | Prompt asks for | Today | Proposed feature plugin (outputs with unit) |
|---|---|---|---|---|
| 1 | `valuation` / stock | "rough DCF sanity check from FCF" | **A**: `free_cash_flow` and `market_cap` are raw; no yield, no DCF | `dcf_sanity`: `fcf_yield_pct` (%), `implied_growth_pct` (reverse DCF at fixed discount rate/terminal multiple, %), label `cheap/fair/expensive_vs_fcf` |
| 2 | `valuation` / stock | "the gap to the analyst mean target" | **A**: `analyst_target_mean` and `price` are raw | `pct_to_target`: `pct_to_target_mean`, `pct_to_target_low`, `pct_to_target_high` (%), `n_analysts` |
| 3 | `valuation` / stock | "P/E, PEG, EV/EBITDA, P/S vs typical levels for the sector" | **D**: no sector baseline in any tool, so the model uses memory | `sector_relative_valuation` (needs a sector-median source; otherwise drop the clause) — **open question** |
| 4 | `valuation` / crypto | "MVRV proxy = price vs the 200-week moving average (get_indicators interval 1wk → sma200)" | ✓/L: `pct_vs_sma.sma200` on `1wk` already is the % gap (default 1wk period 5y ≈ 260 bars, so SMA200 exists). The *ratio* would be A | `mvrv_proxy`: `mvrv_proxy_ratio` (price/SMA200w), label `below/near/above`; reference `pct_vs_sma.sma200` in the focus text |
| 5 | `valuation` / crypto | "NVT proxy = market cap / 24h volume (get_onchain_lite)" | **A**: the tool returns `volume_to_mcap` (the *inverse*), so the model must invert it | `nvt_proxy`: `nvt_proxy` (×), label vs its own history if available |
| 6 | `valuation` / crypto | "distance from ATH, dominance" | ✓ `ath_distance_pct`, `dominance_pct` | — |
| 7 | `valuation` / gold | "compare price trend with the 10Y real yield (DFII10) and DXY … Rising real yields and a stronger dollar are headwinds" | ✓ for size: `DFII10.chg_1m` (pp) and `DXY.chg_1m_pct` (%) are returned. L for direction | `real_yield_change`, `dxy_change`: same numbers plus labels `rising/flat/falling` with a stated threshold, and a **horizon-matched** change (1W/1M/3M) instead of fixed 1M. MIGRATION treated these as missing; they half exist |
| 8 | `valuation` / gold | "Use get_indicators with interval 1wk for the long-run trend" | ✓ labels | — |
| 9 | `macro` / crypto | "crypto's correlation with the Nasdaq" | **D**: no tool returns a correlation, so the model has to invent it | `corr_nasdaq`: rolling 60-day correlation of daily returns vs `^IXIC`/`QQQ` (unitless), label `low/moderate/high` |
| 10 | `macro` / crypto | "policy rate trend" | **D**: `fetch_macro` returns FEDFUNDS without `chg_1m` (monthly series), so no trend exists | `policy_rate_trend`: `fedfunds_chg_3m` (pp), label `cutting/holding/hiking` |
| 11 | `macro` / gold | "Falling real yields / weaker dollar = tailwind" | L (as #7) | `real_yield_change`, `dxy_change` labels |
| 12 | `macro` / gold | "rate-cut expectations" | **D**: no data (no futures-implied path) | source plugin (e.g. FedWatch-like) or drop the clause — **open question** |
| 13 | `macro` / stock | "Rates, the yield curve, inflation and risk-on/risk-off regime" | ✓ `curve_state`, `CPI_YOY`; **D** for "regime" (no definition) | `risk_regime`: label from VIX level/trend + curve (stated rule) |
| 14 | `psychology` / all | "VIX … Extremes are contrarian signals" | **A/L**: `vix` and `vix_3m_avg` are returned, but "extreme" needs a comparison | `vix_zone`: `vix_vs_3m_avg_pct` (%), label `calm/normal/elevated/extreme` |
| 15 | `psychology` / stock, gold | "distance from the 52-week high / gold's distance from its high" | ✓ `dist_from_52w_high_pct`, `dist_from_52w_low_pct` | optional label `near_high/mid_range/near_low` |
| 16 | `psychology` / all | "momentum … moderate momentum tends to persist" | ✓ `ret_1m_pct`, `ret_3m_pct`, `pct_vs_sma50`, `rsi14`; L for "moderate vs extreme" | `momentum_state` label |
| 17 | `psychology` / crypto | "Fear & Greed … euphoria vs capitulation … extreme fear is often a contrarian buy" | ✓ value + label (alternative.me) + `avg_7d`; L for the change | `fear_greed_change`: `fng_minus_avg7d` (pts) |
| 18 | `psychology` / all | "FOMO/panic tone in headlines (get_news)" | qualitative, OK for the LLM | (later: a headline-tone check, not v1) |
| 19 | `business` / stock | "Is the business momentum improving or deteriorating?" | **D**: only single YoY values (`revenue_growth_yoy`, `earnings_growth_yoy`, margins), with no quarter series, so "improving" cannot be derived from tool data | `growth_trend` (needs quarterly financials from a source plugin) or reword to "current growth and margins" — **open question** |
| 20 | `business` / stock | "Check revenue growth, margins, FCF, and analyst targets" | ✓ raw; "analyst targets" → #2 | `pct_to_target` |
| 21 | `technical` / all | Weigh trend → momentum → stretch → confirmation; "Extremes … argue for mean reversion only when momentum is fading" | ✓ labels (`signals`), `pct_to_nearest`. The weighting is LLM judgement | optional: expose `label_score` (the `quant_only` score) as a feature `technical_label_score` so the agent can quote it |
| 22 | `technical` / crypto | "give volatility_state extra weight (elevated volatility = wider outcomes)" | ✓ label | — |
| 23 | `_analyst` | "If the data is older than the horizon ({horizon}), say so and lower your confidence" | **A**: date arithmetic (now − `as_of`/`last_bar` vs horizon) | `data_age`: `age_hours` per tool result, label `fresh/stale_vs_horizon` (or inject the `data_quality` flags into `{context}`) |
| 24 | `_analyst` | "scenario_probs … decimals that sum to 1.0" | the LLM normalises; code re-normalises (`ScenarioProbs.normalized`) | no plugin needed (keep the code normalisation) |
| 25 | `_analyst` | "key_levels: support and resistance prices taken from tool results … moving averages" | copy ✓ (`levels`, `sma`) | — |
| 26 | `judge` | "final_confidence … lower when analysts disagree strongly" | **A**: dispersion of scores | `score_dispersion`: `score_std`, `score_range`, `n_bullish/n_bearish`, label `agree/mixed/split`, injected into the judge input |
| 27 | `judge` | "adjustment … in [−0.2, +0.2] … if an analyst cited numbers no tool returned, stale data" | the clamp is in code ✓; "numbers no tool returned" is **D** | `unverified_numbers` check (S5) + `data_quality` flags in the judge input |
| 28 | `judge` | "catalysts: dated events **inside the horizon** … ISO dates" | **A**: is a date ≤ now + horizon? | inject `horizon_end` (ISO date) into the prompt; check `catalyst_in_horizon` drops/flags others |
| 29 | `bull`/`bear`/`judge` | "Team score S_raw = {s_raw}" | ✓ computed | — |
| 30 | `news_researcher` | "prefer the last 14 days … each with a date if known" | **A** (light): date window vs `now` | inject `since_date` (now − 14 d) into the prompt |
| 31 | `reviewer` | "did the thesis play out … was the exit the stop, a target or the time exit" | trade-based (✗). For forecasts: **A** (realised return, in-band, hit) | `forecast_outcome`: `realized_return_pct`, `hit`, `in_band`, `pinball_*` from the evaluator, injected into the reviewer input |
| 32 | `bull`/`bear` | "No numbers that are not in the reports" | rule only | `unverified_numbers` check on debate turns |

**Summary:** the true arithmetic (A) spots are #1, #2, #5, #14, #23, #26, #28, #30 and #31. The invented-data (D) spots are #3, #9, #10, #12, #13, #19 and #27. #7 and #11 already have their numbers and only need labels and horizon matching. MIGRATION's `mvrv_proxy` and `real_yield_change`/`dxy_change` mostly re-label numbers the tools already return.

---

## 6. Sextant drafts checked against old config.py and code

Each item is marked **wrong**, **missing** or **note**.

### 6.1 `config/models.yaml`
| # | Item | Finding |
|---|---|---|
| 1 | prices for 7 models, `fallback_price`, search $0.014 / Claude $0.010, `reference_price_model`, `default_estimate_usd` | match `config.PRICES`/`FALLBACK_PRICE`/`REFERENCE_PRICE_MODEL`/`DEFAULT_ESTIMATE_USD` ✓ |
| 2 | `"local:*"` key | **note**: old lookup is a *prefix* match (`key.startswith(k)`, also tolerating suffixed ids like `gemini-3.8-flash-preview-…`). The loader must keep prefix matching, not only the glob |
| 3 | `cutoff: null` everywhere | matches ✓. **missing**: the `MODEL_CUTOFFS` env override (decide whether it is still wanted) |
| 4 | `roles.analyst/judge` per mode = flash-lite | old defaults come from `.env` (`ANALYST_MODEL`, `JUDGE_MODEL`, `SCALP_MODEL`); the local DB shows flash-lite as the main analyst ✓. **missing**: per-provider defaults (`CLAUDE_ANALYST_MODEL`, `CLAUDE_JUDGE_MODEL`, `CLAUDE_SCALP_MODEL`; local → `local:<LOCAL_MODEL>` for every role) and the "one provider per run" rule |
| 5 | `roles.helper` | **new** (old News Researcher = analyst model; reviewer = cheapest Gemini/local). Record as a behaviour change |
| 6 | comment "judge … also used by bull / bear" + `thinking.judge: medium` | **wrong vs old behaviour**: the debate used the judge *model* but `ANALYST_THINKING` (low). Add `thinking.debate: low` (or a debate role) |
| 7 | `thinking.helper: low` | old News Researcher called `run_agent` without `thinking`, so it got the default `ANALYST_THINKING` (low) ✓ |
| 8 | `search.claude_web_search_tool` | ✓. **missing**: Claude web search `max_uses: 3` |
| 9 | `concurrency.max_concurrent_runs: 2` | value ✓ (`MAX_CONCURRENT_RUNS`), but it is an API setting placed in models.yaml. Better in `settings.yaml` (note) |
| 10 | model ids/prices | the file says "verify with providers": still unverified (S10) |
| 11 | provider inference | **missing**: old `provider_for` (`claude*` → claude, `local:` → local, else gemini). Here `provider:` is explicit per model, which is fine, but an unknown id needs a rule |

### 6.2 `config/settings.yaml`
| # | Item | Finding |
|---|---|---|
| 1 | `horizons` (intervals, minutes 10080/43200/131040, steps) | match `HORIZONS` ✓ |
| 2 | `sigma.lookback`, `scalp_horizon_returns`, `min_horizon_returns: 30` | match `SIGMA_LOOKBACK`, `SCALP_SIGMA`, `MIN_HORIZON_RETURNS` ✓ |
| 3 | `agents.max_turns 8 / max_turns_scalp 3 / timeout_s 60` | ✓ (`MAX_AGENT_TURNS`, orchestrator, `AGENT_TIMEOUT_S`). They are duplicated in `pipelines/*.yaml`, so pick one source of truth |
| 4 | `tools.max_tool_bytes 2048`, TTLs 60/900/21600, `default_period` | ✓. **missing**: the `-60` envelope margin used when trimming, `INTRADAY_INTERVALS` (TTL choice, date format), `VALID_INTERVALS` |
| 5 | `evaluation.min_n 30`, `calibration_min_n 50` | ✓ |
| 6 | `evaluation.bootstrap_samples: 1000` | **wrong/ambiguous**: `stats.N_BOOT = 2000` (default for `block_bootstrap`/`bootstrap_diff`); report uses 1000 overall, 500 buckets, 300 per-model/ablation. Store all four, or decide |
| 7 | `temperature: 0.2` | ✓ (`PRO_TEMPERATURE`); local backend also defaults to 0.2 |
| 8 | **missing** | `lambda: 0.5`, `mc_paths: 10000`, `fan_points: 100` (only in a pipeline comment); judge cap is in the pipeline ✓; News Researcher `max_turns: 3`; debate/judge `max_turns: 1`; data-quality thresholds (`_DAILY_MAX_AGE` 4 d stock/gold, 2 d crypto; intraday 3 × step; missing-bars 10 % crypto, 5 d/15 d gaps); `actual_price` wait rules (≥ 1 d, 4 d lag); sentiment proxies (SPY/BTC-USD/GC=F); macro `chg_1m` = 22 obs; `fetch_url` 1,500 chars; `web_search` limit ≤ 10; point-in-time window `10y` → `tail(253)`; PIT `get_indicators` `tail(400)`, `get_price_history` default `3mo`; `price_and_sigma` swing fetch interval `1d` |

### 6.3 `config/mcp_servers.yaml`
| # | Finding |
|---|---|
| 1 | `command: [python, -m, mcp_server.server]`: **risk on this Windows host**. `python` resolves to whichever interpreter is first on PATH (here Miniconda 3.14 or the WindowsApps stub), not the project venv. The old client used `sys.executable`. Resolve `python` to `sys.executable` in core, or allow `{python}` |
| 2 | Old server name `market-data-mcp` / `market-data`; new `sextant-data` (fine, record) |
| 3 | **missing**: `cwd` (old used the repo root), `read_timeout` (old 60 s), env passthrough (old passed `ORACLE_DB` to the subprocess, so it needs `SEXTANT_DB`) |

### 6.4 `pipelines/swing_default.yaml`, `pipelines/scalp_default.yaml`
| # | Finding |
|---|---|
| 1 | Weights (swing and scalp) match `config.WEIGHTS` ✓; scalp omits zero-weight agents, the same effect as old `active = weight > 0` ✓ |
| 2 | Swing debate turns/words, judge `max_adjustment 0.2`, `price_and_sigma` lookbacks, scalp `max_turns 3`, no news/debate in scalp, judge on in scalp ✓ |
| 3 | **wrong/inconsistent**: swing baselines `[random_walk, momentum, sma_trend, quant_only]`; ARCHITECTURE §5 example `[random_walk, momentum, quant_only]`; scalp `[random_walk, momentum, quant_only]`. `momentum` / `sma_trend` / `quant_only` are undefined for scalp bars (§3.3.1); `quant_only` in scalp would compute swing-style labels on 1m bars |
| 4 | **missing**: `forecast.params` (`lambda`, `paths`, `seed` policy) are only a comment; the experiment hash needs them resolved |
| 5 | **missing**: debate `model_role`/`thinking` (see 6.1 #6); News Researcher `max_turns 3`; judge/debate `max_turns 1` |
| 6 | **missing**: failure policy flags (which stages are required); old: only resolve/budget/price are fatal |
| 7 | `news: {search: auto}`: fine; the comment lists `news_search | news_tool | news_web` but the stage maps them to researcher modes `search/tool/web`. Keep the mapping in the stage |
| 8 | note: the `data_quality` stage's effect on the run is undefined (§3.3.10) |

### 6.5 `templates/`
| # | Template | Finding |
|---|---|---|
| 1 | all | **missing**: no `tests/` folder in any template, though CLAUDE.md requires every plugin to ship tests, so a copied template fails its own rule. **missing**: templates for `stage` (ARCHITECTURE §11 lists it), `forecaster`, `aggregator`, `metric`, `check` |
| 2 | `source/tool.py` | puts `as_of` **inside** `data`; the old envelope is `{"as_of", "data"}` at top level, and that is what ported prompts and `pit_executor` expect. Decide where the envelope is built (core runner) and keep the old shape. The error path returns no provenance/`as_of` (old error envelope had `as_of`) |
| 3 | `source/tool.py` | `params: dict`, while ARCHITECTURE §4.1 shows a typed `Params`. Contracts are not written yet (S1); keep consistent |
| 4 | `source/plugin.yaml` | fine; `point_in_time` default false ✓. Consider `payload_max_bytes` (default 2048) |
| 5 | `feature/algo.py` | hard-coded `0.5` label threshold should be a param (thresholds change results, so they belong in the hash); uses `round(..., 2)`, while old `_r` rounds ≥ 1000 to 2 dp, else 4 dp. A shared rounding helper is needed for byte-identical `compute_all_v1` |
| 6 | `feature/plugin.yaml` | `requires_env` missing (common field per ARCHITECTURE §4) |
| 7 | `agent/agent.yaml` | **missing**: `display_name` (psychology shows "Sentiment"), per-mode/provider `max_turns` overrides are only described in comments; `model_role` has no `thinking` override |
| 8 | `agent/focus/v1.md` | fine; front matter ✓ |
| 9 | `method/method.md` | front matter lacks `name`/`description` (the UI lists methods) |

### 6.6 `.env.example`
| # | Finding |
|---|---|
| 1 | **Security (resolved):** at the start of S0 the *working-tree* `.env.example` held what looked like real `GEMINI_API_KEY` / `FRED_API_KEY` values and a LAN `LOCAL_BASE_URL`. The committed version (`08c1a3c`, the only commit that contains the file) has them blank and uses `localhost`. Git history never held them. Rotate the keys only if that file was shared outside this machine |
| 2 | **missing vs old**: `MODEL_CUTOFFS` (if kept), `MAX_CONCURRENT_RUNS` is in models.yaml instead (fine). Gone on purpose: `LLM_PROVIDER`, `*_MODEL`, `*_THINKING`, `ENABLE_SEARCH`, `AGENT_TIMEOUT_S`, `PRO_*`, `AUTO_SCALP_*`, `ORACLE_DB` → `SEXTANT_DB` |
