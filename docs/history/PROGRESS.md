# Progress

P0–P5 record the Funny Oracle migration. The research-workspace milestones follow the implementation plan.

| Checkpoint | Status |
|---|---|
| **P0** Inventory | done: `docs/old_inventory.md`; decisions D1–D11 in MIGRATION.md §2 |
| **P1** Core scaffold | done |
| **P2** Sources + features + baselines + baseline backtest | done |
| **P3** LLM path to `cli.py run --mock` (incl. Graham test) | done |
| **P4** Forward evaluation + ≤ 5 real runs | **done, waiting for user review** |
| **P5** API + UI | **done on branch `p5-api-ui` (not merged, not pushed)** |
| **Phase 0** Sextant takeover audit | Complete |
| **R1** Research Report Reader | Functionally successful in owner review. Visual feedback is addressed in the R1.1 prototype. |
| **R1.1** UX and Visual Redesign | Owner-approved and verified. See [R1.1_REPORT.md](R1.1_REPORT.md). |
| **R2** Asset Workspace and Current Financial Data | Owner-approved as part of the completed redesign. See [R2_REPORT.md](R2_REPORT.md). |
| **R3** Controlled Real AI Execution | Implementation and visual direction approved for live validation. See [R3_REPORT.md](R3_REPORT.md). |
| **R3.V** Real-world Validation | Owner approved the Local and Gemini workflows after reviewing [R3_VALIDATION.md](R3_VALIDATION.md) and [MODEL_COMPARISON.md](MODEL_COMPARISON.md). |
| **A1–A4** Targeted reliability | Owner-approved data semantics, news context, cost transparency and future request telemetry. The proposed R3.Q initiative was cancelled. |
| **R4** Research Lab and Tools | Owner-approved. See [R4_REPORT.md](R4_REPORT.md). |
| **Release checkpoint** | Original redesign scope complete. Setup, research and plugin guides are verified and ready for owner review. See [FINAL_REVIEW.md](FINAL_REVIEW.md). |
| **V2 Product UI** | Work on `codex/ui-ux-v2`, with offline verification and review artifacts tracked in [UI_UX_PROGRESS.md](UI_UX_PROGRESS.md). |

## R1 — Research Report Reader

- Saved reports lead with the committee verdict, investment thesis, risks, invalidation and disagreement. Analyst summaries, debate, forecasts and snapshots are readable directly from the report.
- History opens at `/runs` and supports a ticker in the URL. Existing mock execution, replay and imported records are available through the reader. Supplemental market history loads only when requested.
- A nonexistent SQLite file now produces empty evaluation, budget and historical model-estimate inputs without initializing a database during a read. R1 required no schema migration.
- Verification, Chrome captures and known limits for the original reader are in [R1_REPORT.md](R1_REPORT.md).

## R1.1 — UX and Visual Redesign

- Saved runs now open into five views with persistent asset and run context. The Overview pairs the saved committee view with forecast metrics and a visual comparison of analyst scores. Analysts and Data & Evidence show a single selection at a time.
- A failed analyst is visibly distinct from an absent analyst. Its saved partial output remains available on demand and its score is excluded from the Overview comparison. Known scripted mock metrics receive display labels. Free-form report text and the original snapshot payloads remain available.
- Open the loopback URL printed by `.venv\Scripts\python.exe scripts/ui_smoke.py --serve` after building `web/dist`, then visit `/run/r1-swing`. `/run/r1-partial?view=analysts&analyst=valuation` reproduces the failure state. The fixture copy uses offline data and the scripted mock model.
- Review captures cover [Overview](../../review/r1.1/01-overview.png), [Analysts](../../review/r1.1/02-analysts.png), [Debate](../../review/r1.1/03-debate.png), [Forecast](../../review/r1.1/04-forecast.png), and [Data & Evidence](../../review/r1.1/05-data-and-evidence.png). Additional captures show [failed analyst output](../../review/r1.1/06-failed-analyst.png) and [the 390 px layout](../../review/r1.1/09-narrow-overview.png).
- The production build passed, 535 Python tests passed, and all 49 offline Chrome checks passed. The BTC-USD scalp fixture lacks 15-minute bars. The existing per-bar volatility fallback is now shown in Overview and Forecast.
- In the 1440 px Chrome walkthrough, the conclusion, uncertainty and analyst positions fit on the first screen. One selection opens an analyst's reasoning, the Forecast explains the range next to the fan, and a saved evidence link opens readable data directly. The 390 px view retains all primary navigation and uses locally scrollable tables. This was a fixture walkthrough. Independent first-user comprehension remains for visual review.

## R2 — Asset Workspace and Current Financial Data

- Research is the landing page. Asset discovery, adjusted price and volume history, technicals, fundamentals, macro and news work before the user runs any analysis. The asset page opens the latest saved report and a ticker-filtered History.
- Market reads use existing fetchers and feature plugins. Source and observation times are visible with distinct fixture and provider labels. Recorded reads are isolated from the live cache. No migration was required.
- The full regression suite passed 547 Python tests. The production build and all 69 offline Chrome smoke checks passed. Desktop and 390 px captures of discovery and all five asset views are linked in [R2_REPORT.md](R2_REPORT.md).

## R3 — Controlled Real AI Execution

- The asset workspace opens analysis configuration with a scripted mock default. The dedicated loopback launcher can expose approved Local and Gemini Swing profiles, with separate preview and confirmation before execution.
- The additive job migration backs up an existing database. The worker and CLI share execution ownership. Durable jobs support exact-submit idempotency, cooperative cancellation, recoverable status and no automatic restart of unfinished runs.
- The live workspace uses the existing SSE stream and polls durable status. It shows analyst reasoning, findings and progress before the saved report opens. The fallback for the BTC intraday fixture remains visible in the saved report.
- Full regression, Chrome captures and the manual live validation procedure are in [R3_REPORT.md](R3_REPORT.md). The owner reviewed the genuine runs in R3.V and approved the workflows.

## R4 — Research Lab and Tools

- Research Lab retains the History, Experiments and Evaluation URLs. It adds filter-before-page history, recovery links for managed jobs, scoped experiment and outcome review, and readable baseline and sample information under evaluation plan v2.1.
- Tools uses the existing registry for a read-only inventory and pipeline and model views. The prompt editor still handles immutable versions and explicit activation.
- New macro snapshots leave CPI YoY unavailable when the comparison month is missing and distinguish rates in percentage points from index changes in percent. News uses deterministic issuer matching. The source manifests are versioned at 1.1.0 and saved evidence is preserved.
- The preview itemizes the existing admission estimate and reports tracked observations with sample counts. Future provider responses record request timing and available telemetry in the usage ledger. Both genuine NVDA reports, jobs and all snapshots still match their R3.V archives.

## P5: done on branch `p5-api-ui` (2026-11-28)

Rebased onto `main` @ `879f8f9`. Worked in the worktree `D:\sextant-p5`.
The main working directory and `D:\sextant\data\sextant.db` were only read:
the DB was copied once with the SQLite backup API from a `mode=ro` connection.

| Commit | What |
|---|---|
| `30e4119` | **core (approved):** `core.store.connect(readonly=True)` + `readonly_scope()`, a generic extension point |
| `ee5592b` | **core (approved):** `RunContext.snapshot(...)`; `price_and_sigma` snapshots `price_now` and σ. Forecasts equal a golden recorded before the change |
| `21d3c3f` | `scripts/copy_dev_db.py` (backup API); `data/dev.db` ignored |
| `a978533` | S8 API: runs + SSE + MockRunner replay, read routes with provenance, read-only GETs |
| `66fcce4` | Prompt versions: a new version per edit, a confirmed repoint = a new experiment |
| `083c473` | API: empty history instead of 404; evaluation refused on fixture prices |
| `01d2935` | S9 UI: Runs, Run, Snapshot, Evaluation, Prompts, Experiments; sandboxed headless smoke |
| (this) | docs |

"Done when" (MIGRATION §3 P5):
- **`pytest api/tests` green:** 21 API tests; the full suite has 529 passed on the rebased branch, offline.
- **`curl -N /api/runs/<id>/events` streams a full mock run:** on `data/dev.db`, 58 events from `run_started` to
  `run_done`, gap-free ids, stored as a new experiment.
- **`npm run build` OK.**
- **Headless smoke** (`scripts/ui_smoke.py`, Chrome) passes 23/23 checks with 0 console errors. It covers:
  - every page renders on mock data;
  - a prompt edit creates the next version (v5 on the rebased branch, since `main` has valuation focus v4), and
    the version in use is byte-unchanged;
  - the repoint needs the explicit confirm, and the next run is a new experiment;
  - provenance click-through: P50 → forecaster id@version + params → snapshot → yfinance URL; agent tool call →
    snapshot;
  - replay, a legacy run page, and the experiment diff.

  It runs in a temp sandbox, so the repo's prompts and plugins are unchanged.
- **Read-only:** a test checks that the DB file is byte-identical after every GET route, and that a write inside a
  GET fails.
- **Mock runs only:** `POST /api/runs` has no provider or model field and refuses unknown fields with 422.

Reused old web code (logic only, restyled):
- `hooks/useRunStream.ts`: SSE resume and dedupe by seq;
- `fanTimes` from `components/ForecastChart.tsx`: trading-day steps;
- the number formatters from `lib/format.ts` and `pro/ui.tsx`;
- the fetch wrapper from `lib/api.ts`.

Nothing else from the old web code is used: no styles, components, names or wording.

## Doc / code mismatches found in P5

| # | Mismatch | Status |
|---|---|---|
| 1 | ARCHITECTURE §9/§10 described a larger UI (Sources, Connectors, Algorithms, Agents, Pipelines, Settings pages) and PUT routes | Fixed: §9/§10 now describe what P5 built; editing routes are listed as not built |
| 2 | `price_now` and σ had no snapshot (the stage called `fetch_ohlcv` directly) | Fixed with `ctx.snapshot` (approved core change) |
| 3 | `core.store.connect()` could not open read-only; the report, cost and experiment readers always used read-write connections | Fixed with `readonly=True` / `readonly_scope()` (approved core change) |
| 4 | `bull_reply@vN` follows the `bull` agent's template version: it cannot be activated on its own | Recorded; the UI and API say so |
| 5 | Evaluations have no snapshot of the actual price (the evaluator fetches bars and stores only the price) | Recorded: provenance shows "evaluator, yfinance bars at target time" |
| 6 | Pipeline-run events are renumbered by the API buffer (`seq` gap-free per stream); the core `seq` is not kept | Recorded (same as Funny Oracle) |

## P3: done (2026-11-28)

| Commit | What |
|---|---|
| `fda3854` | S4: LLM gateway, providers (gemini, claude, openai_compat), mock, tools stack with snapshots, cost |
| `7369e90` | S5: YAML agents, v1 prompts (byte-identical to Funny Oracle v2), checks |
| `3579d1a` | S6: pipeline runner, built-in stages, record, `cli.py` |
| `6d8a82f` | D4 (behaviour): v2 prompts use tool numbers only; agents inject the D4 features |
| `35df098` | Graham number end to end, zero changes under `core/` |

Results:
- **Tests:** `pytest -q` → **463 passed**, all offline.
  - Ported: `test_llm.py`, `test_local_llm.py`, `test_cost.py`, `test_mcp_client.py`, `test_orchestrator.py` and `test_events.py` (as pipeline tests), plus the P7 point-in-time executor tests.
- **Mock run:** `python cli.py run NVDA swing 1M --mock --offline` persists one experiment with:
  - snapshots with provenance;
  - features (indicators and D4);
  - 5 reports;
  - aggregate and judge rows (with the debate);
  - the primary forecast and 4 baselines.
- **Experiments:** changing a plugin version, a plugin param or a prompt version gives a new experiment. The same seed reproduces the forecast.
- **Prompts:** the v1 templates and focus files are byte-identical to Funny Oracle v2 (sha256), and a rendered v1 system prompt equals the old construction.
- **Checks:** a planted inconsistent report (score +0.7 with three ▼ points) and a planted invented number are both flagged.
- **Graham:** a feature plugin, a method card, the valuation `agent.yaml` (1.2.0) and focus v3. `git diff 6d8a82f..35df098 -- core/` is empty. The feature is disabled by default and inert while off. When enabled:
  - the method card reaches the valuation system prompt and the value reaches its user prompt;
  - the value is recorded with its snapshot;
  - the feature enters the experiment config.
- **Local LLM smoke test:** one call, OK in 3.18 s. The server-reported model `local:prism-ml/bonsai-27b` is recorded in `llm_usage` and `data/smoke_local_llm.json` (git-ignored). No paid calls were made.

## Doc / code mismatches found in P3

| # | Mismatch | Status |
|---|---|---|
| 1 | ARCHITECTURE §6 said mock mode replays recorded runs. It is now a scripted `mock` provider; replaying stored runs as event streams comes back with the API (P5) | Fixed in ARCHITECTURE §6 |
| 2 | ARCHITECTURE §4.4 / §11 lacked the agent `features:` / `output:` fields and the new core files (`sources.py`, `data/`, `agents.py`, `features.py`, `context.py`, `record.py`) | Fixed. `core/stages/` is one module, not one file per stage |
| 3 | MIGRATION said tools go "MCP → snapshot". In-app agents now call source plugins in process (`SourceExecutor`); MCP is used for external servers and for Claude Code | Recorded |
| 4 | Only `resolve_asset`, `budget_check` and `price_and_sigma` are required stages. A broken prompt template therefore degrades the run (no reports, S = 0) instead of aborting it | Open question 1 |
| 5 | `data_age` sees only tool results fetched before the analysts start (the feature pre-fetch), not each agent's own later calls | Recorded |
| 6 | A check with `on_fail: retry` is treated as `flag`; re-asking the model is not in v1 | Recorded |
| 7 | `llm_usage.model` stores the requested model id; the served id goes into the agent report's `model`. They were the same in the smoke test | Recorded |
| 8 | Funny Oracle's scoreboard tests (`test_evaluation_and_metrics`, `test_actual_from_bars`) are not ported yet | Belong to the P4 evaluator |
| 9 | CLAUDE.md's "Add an agent" recipe doesn't mention `features:` / `output:` | Not fixed (CLAUDE.md untouched) |

## P4: done (2026-11-28)

| Commit | What |
|---|---|
| `579ebfb` | analysts and judge are required stages: no report or no verdict → the run stops, nothing is stored (behaviour change) |
| `4aa480e`, `83aacaa` | mock runs tagged `mock`; one `headline_filter` used by cost, evaluation, report, calibration |
| `00ba46e` | `docs/evaluation_plan.md` v1 (now superseded) |
| `616334f` | evaluator, report, calibration, ablation, legacy import, `cli.py evaluate / report / import-legacy`, README |
| `8960a92` | **`docs/evaluation_plan_v2.md`**, written and committed before any run result |
| `8ab48d6` | plan v2 in the report; `smoke` / `scheduled` tags; per-run cost cap (`--max-run-usd`) |

- **Tests:** 492 passed, offline.
- **Legacy:** 27 Funny Oracle predictions in experiment `legacy-funny-oracle`, tagged `legacy`, excluded from headline numbers.
  - 7 are evaluated: the 6 imported with outcomes, plus #27 NVDA 1W evaluated today.
  - 20 are pending: 1M forecasts due 2026-12-19/20.

### Paid smoke runs (approved, tagged `smoke`, no verdict)

All on gemini-3.5-flash-lite, each capped at its estimate. **Total $0.1349 (≈ ฿4.45)** of the approved $0.65 ceiling.

| Run | Cost (cap) | Time | Primary P(up) | P10 / P50 / P90 | Outcome |
|---|---|---|---|---|---|
| NVDA swing 1M | $0.0207 ($0.20) | 18.3 s | 0.55 | 126.88 / 153.37 / 185.54 (now 150.49) | pending, due 2026-12-28 |
| BTC-USD swing 1M | $0.0508 ($0.20) | 17.3 s | 0.48 | 50,137 / 59,247 / 69,641 (now 59,607) | pending, due 2026-12-28 |
| GC=F swing 1M | $0.0513 ($0.20) | 16.2 s | 0.45 | 3,232 / 3,606 / 4,015 (now 3,640) | pending, due 2026-12-28 |
| BTC-USD scalp 15m | $0.0121 ($0.05) | 8.4 s | 0.503 | 59,427 / 59,612 / 59,792 (now 59,610) | actual 59,562 (down): inside the band; Brier 0.253 (random_walk 0.25, momentum 0.161) |

One evaluated forecast is an anecdote, not evidence: smoke runs carry no verdict (plan v2 §5). The headline report (saved as report 1) correctly has no confirmatory or exploratory data: 0 scheduled runs, 8 excluded.

### Findings from the smoke runs: fixed after review (2026-11-28)

| # | Fix | Commit |
|---|---|---|
| 1 | The experiment hash covers every enabled plugin the pipeline can use, for any asset type. Runs on stocks, crypto and gold now share one experiment; disabled plugins are left out, and the per-run seed is not hashed. The four smoke runs keep their old experiments 2–5; new runs get a new one | `220bb5e` |
| 2a | New feature `fundamentals_pct`: growth, margins and ROE as ready-made percent (1.032 → 103.2) | `c260856` |
| 2b | business 1.2.0 (focus v3) and valuation 1.3.0 (focus v4) inject it and tell the model never to convert fractions | `c4abcd2` |
| 2c | `unverified_numbers` 1.1.0 also checks against the shared news brief | `12c40a6` |

Also:
- **Plan:** `docs/evaluation_plan_v2.md` addendum v2.1 (`4c8d369`). No scheduler, budget stays ฿100, so no cell can reach a verdict and all results are exploratory. No rule changed.
- **README** (`5385732`): manual paid runs with `--max-run-usd`, the budget guard and `--tag smoke`.
- **Tests:** 501 passed, offline. No paid call was made in this step.

## Next

- Owner review of the release checkpoint and startup guide. [FINAL_REVIEW.md](FINAL_REVIEW.md), [README.md](../../README.md).
- During regular research, inspect due outcomes and baseline comparisons under plan v2.1. Any further paid test needs separate approval for its exact configuration and cost.

## Open questions

1. Rotate the keys seen in the working-tree `.env.example` only if that file left this machine (they were never committed).
2. P5: should the evaluator snapshot the bars it used for the actual price (P5 mismatch 5)? Evaluations would then
   have full provenance.

## Ideas, not scheduled

See [`docs/ideas.md`](../ideas.md). Candidates found in P0 that are not scheduled:
- a `corr_nasdaq` feature;
- a sector-median valuation source;
- quarterly financials for a business-momentum feature;
- the forecast reviewer (D6);
- LLM backtests.
