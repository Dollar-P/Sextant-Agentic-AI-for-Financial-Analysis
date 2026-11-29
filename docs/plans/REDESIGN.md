# Sextant — Research Workspace Redesign

R1.1 is visually approved. R2 under [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) is implemented and awaits owner review. See [R2_REPORT.md](../history/R2_REPORT.md) for the verified behavior.

Baseline: Phase 0 `AUDIT.md` and `AGENTS.md`, audit start commit `f44c58d`, branch `codex/research-workspace`.

## 1. Product intent

Sextant is a local-first, modular AI financial research terminal for a human analyst, not a game or merely a forecast viewer. Preserve the plugin-first engine and scientific evaluation; make data and conclusions accessible independently of infrastructure details. The primary success criterion is that the owner can find an asset, inspect market evidence, read a prior thesis, initiate an explicitly authorised analysis, and inspect its outputs without CLI or raw JSON.

Working assumptions (confirm with owner before changing scope): single-user local deployment, US equities as the first polished workflow, English interface and reports, existing React/TypeScript/Vite/plain CSS + FastAPI/SQLite stack, current swing pipeline as the reference. Keep existing crypto, gold, scalp, CLI, old URLs, and saved records functional; do not claim equivalent coverage for unverified asset types. No paid or local LLM calls during development without the explicit approvals in AGENTS.md.

## 2. Product principles

- Asset-first, rather than run-first. Run UUIDs, hashes and provider details are secondary navigation.
- Data is useful without AI. Fetch and render data explicitly; never start an LLM call merely by opening a page.
- The saved research report is a first-class artifact; the forecast is one section of it, not a substitute for analysis.
- Distinguish live/current data, saved run evidence, fixture data, derived metrics, and forecast/evaluated outcome. Show observation time and fetch time separately when available; label missing timestamps rather than inventing them.
- Surface partial coverage, failures, flags, stale values and missing evidence. No fabricated values, unsupported citations or implied calibration. `reasoning` is a generated report summary, not a full internal transcript.
- Use progressive disclosure for logs, raw JSON, costs, versions and configuration; do not hide the thesis or principal evidence behind it.
- Preserve plugin contracts, immutable prompt versions, experiment IDs, baselines, tags/exclusions, offline fixture operation, and evaluation plan v2.1. No unapproved forecasting or statistical behavior changes.

## 3. Information architecture

Proposed routes are illustrative and may be reconciled with existing React Router routes in the implementation plan. Maintain deep links and backwards compatibility.

| Destination | Purpose |
| --- | --- |
| Research (`/`, `/asset/:ticker`) | Search and select an instrument; overview, data, prior analyses and launch research |
| Analysis (`/run/:id`) | Saved and active run report, evidence, forecast and diagnostics |
| History (`/runs`) | Filter and recover runs by ticker, date, mode, horizon, provider, status and experiment where supported |
| Research Lab | Existing evaluation and experiment comparisons; keep `/evaluation`, `/experiments` |
| Settings / Tools | Existing prompts, read-only plugin/model/pipeline metadata; keep `/prompts` |
| Evidence (`/snapshot/:id`) | Snapshot details and backlinks; accessible directly from analysis |

Top bar: asset search, selected asset, data mode/freshness, and current run status. Research should be the default. Do not make a dashboard of arbitrary metrics or a generic drag-and-drop builder the first screen.

### 3.1 Asset workspace

- Header: canonical symbol, name if available, asset class, currency/exchange if verified, latest available observation and data status. Search supports curated results offline and clearly labelled optional remote lookup. Distinguish ambiguity and unsupported asset classes.
- Overview: price history with range controls, OHLCV/candlesticks and volume (where bars are available); latest saved thesis if present, with run time, horizon and provider. No prior analysis is a normal empty state. Do not imply live price from a delayed historical close.
- Data: Market / Technical / Fundamentals / Macro / News as sections or tabs, limited to supported sources. Render typed values, units, dates, tool/provider identity, relevant errors. Historical series only where available. Current yfinance fundamental statistics are not full historical financial statements. Unsupported data categories may be labelled unavailable rather than implemented with invented payloads.
- Analysis history: per-asset saved runs, searchable/filterable, clear mock/real/legacy tags, open report with one action. Preserve historical evidence separate from current data.
- Run Analysis opens a deliberate configuration and confirmation flow, not an automatic action.

### 3.2 Report reader

Default landing shows a verdict/headline and readable summary, data/run timestamps, model/provider, coverage and flags; key drivers, opposing arguments, and invalidation conditions wherever persisted. If no verdict exists, show that explicitly. Never generate missing summaries on page load.

Sections:
1. Overview: verdict, raw/judged directional scores with labels, major risks, agent disagreement; present model self-reported confidence separately from estimated P(up).
2. Analyst reports: agent selector plus full stored reasoning summary, key points, invalidation, sources, scenario probabilities, key levels, typed extras when available, evidence links. Missing or failed agent reports remain visible as such. Unknown extras use safe generic rendering; JSON is optional.
3. Debate & news: readable ordered debate turns, structured judge fields and news links when present; scalp/no-debate paths show not applicable rather than empty broken panels.
4. Forecast: quantiles, P(up), fan, baseline comparison, realized outcome when available, and explicit model assumptions / unvalidated calibration caveat. Do not use historical closes fetched later as if they were original inputs. Label the run input bar `as_of` and target separately; retain existing fan contract and avoid unsupported calendar precision.
5. Evidence: show snapshots, stored source links and timestamps; link to existing evidence route. Do not claim a generated statement is linked to a specific datum if only report/tool-level links exist. Show unavailable or legacy-thin evidence honestly.
6. Diagnostics: IDs, prompt versions, experiment, token/cost usage, trace/error details, replay and raw JSON.

### 3.3 Active analysis

Reuse SSE and typed run artifacts. Show ordered stage progress, completed report cards where events contain structured data, partial errors, and final report. Progress is not a private chain-of-thought feed. Support reconnect with existing event cursor; handle interrupted streams and finalization race. Never present replay as a new live or paid run.

## 4. Data/API design boundaries

Reuse `GET /api/tickers/search`, `/history/{ticker}`, `/runs`, `/runs/{id}`, `/runs/{id}/events`, `/snapshots/{id}`, `/pipelines`, `/models`, `/registry` and existing API/read model helpers. Review `api/routes/market.py`, `api/queries.py`, `web/src/lib/api.ts`, `web/src/pages/Run.tsx`, `useRunStream.ts`, `FanChart`, and existing format/provenance components before replacing them.

Propose a small typed analyst-facing data read model, not a second provider subsystem. For each data category define fields, units, observation/availability/fetch timestamps, source attribution, error status and actual asset support. Reuse `core/data/` transport, normalization and pure feature computations. Keep bounded ~2 KB model tool payloads and snapshots unchanged; analyst-facing chart series must not be constrained to the LLM payload. If extending core, explain why and propose a generic extension point according to AGENTS.md. Separate current data from immutable evidence. Do not make an arbitrary plugin invocation endpoint or expose secrets. GET/HEAD/OPTIONS must remain SQLite read-only, including when no database exists; if cache writes are needed, use an explicit controlled write path or an uncached read implementation. Ensure offline requests cannot accidentally invoke remote yfinance search or live providers.

For historical research, only assert point-in-time coverage supported by the actual manifests and executor. Do not market current fundamentals, macro, news or sentiment as historical as-of data. The existing price snapshot is incomplete (not full bars); display this limitation and defer comprehensive historical reconstruction rather than fabricate it.

## 5. Real-model execution policy

Existing `POST /api/runs` is mock-only. Extend deliberately rather than just deleting the hardcoded mock. Reuse existing gateway, pipeline, model role routing, budget guards, run records and SSE. Mock remains safe default. Models and modes/horizons should be validated against server configuration and pipeline support, not arbitrary user-entered model IDs or remote hosts. Distinguish fixture/offline data from mock provider.

Before executing real models, establish local-only binding and explicit server opt-in; do not expose the current unauthenticated app on a network. If shared deployment is requested later, design authentication/authorization first. Credentials stay server-side. Display provider, role models, horizon, data mode, estimated cost/uncertainty, configured cap, and confirmation. Paid runs require explicit user approval after estimate; local model runs require an intentional selection/approval. No automatic retries of entire paid runs. Validate confirmation and budget server-side, reject duplicate submissions, and serialize real-run admission initially to reduce concurrency budget races. Do not describe a budget estimate as a guaranteed cap; current guard checks before/after calls and may overshoot. Consider next-call reservation where feasible; otherwise disclose limitations and enforce conservative policy.

Define queued/running/completed/partial/failed/cancelled/interrupted states as appropriate to actual engine behavior. Before enabling real runs ensure failures and restarts have a durable minimal job/status record (add a compatible, tested migration if necessary), no accidental re-execution, and retained usage/snapshot references. Implement safe cooperative cancellation if supported; otherwise explain inability to interrupt an in-flight provider call and distinguish stop-after-current-call behavior. Never lose ability to inspect prior records. Do not claim provider availability until tested by user-approved smoke.

## 6. Delivery order

### R1 — Read existing analysis (P0)
- Fix fresh database 500s for evaluation/budget while preserving read-only GET; improve fresh installation empty states and offline smoke seed assumptions.
- Redesign saved run page into report reader; preserve all existing fields and provenance, replay and routes. Reuse fixture-backed saved records, including legacy and partial cases.
- Add direct asset links / filtered history; make current versus saved evidence distinct.
- Exit: a user can open a saved fixture-backed run and read thesis, one analyst report, debate when applicable, forecast and one evidence snapshot without raw JSON. Fresh database works. No real calls.

### R2 — Asset workspace and data (P0)
- Add search, asset route, history by asset, OHLCV and volume with range control; use existing endpoints and improve explicit no-data/error handling.
- Add minimal analyst-oriented technical, current fundamentals, macro and news data where supported; reuse source and feature calculations with typed metadata. If any category lacks a viable read contract, expose an honest gap and document follow-up rather than build a new data warehouse.
- Exit: find NVDA offline using curated search, inspect fixture-backed bars and supported source data before any AI run, identify source and freshness, open saved report. No unapproved network or LLM calls in tests.

### R3 — Controlled real analysis (P0)
- Implement section 5, configuration/confirmation and active run experience; persist recoverable status for costly jobs before exposing real execution. Keep existing mock and CLI behavior.
- Exit: tested using mock/fake adapters, including admission, invalid config, budget rejection, duplicate submission, partial failure, reconnect, restart and cancellation semantics. User separately approves a small actual local or paid smoke run; without that approval mark live execution unverified. User can retrieve result by ticker.

### R4 — Research Lab and specialized tools (P1)
- Correct run filtering before limit; distinguish pending, overdue, excluded and missing outcome; make experiment scope consistent. Improve evaluation readability, sample sizes/intervals, baseline comparisons, ablation and calibration caveats. Keep plan v2.1 and historical semantics unchanged unless a new plan is explicitly approved before results.
- Expose installed plugin categories, manifests, enabled/rejected status, parameters and supported assets as read-only inventory; keep existing prompt editor with immutable version and confirmed activation. Consider safe limited configuration editing only after user validates core workflows.
- Exit: reproduce existing evaluation behavior, demonstrate correct scopes and exclusions; find a plugin and understand its role without reading Python code.

Deferred P2: generic plugin authoring UI, arbitrary pipeline builder, free-form chat, durable raw model transcripts, comparative workspaces, watchlists/screening, comprehensive financial statements and new data providers, calibrated live predictions, LLM backtesting, automatic scheduling. Preserve extension points; do not silently implement these in R1–R3.

## 7. Verification and acceptance

Use existing AGENTS.md conventions; do not change `main` or Funny Oracle. Use disposable databases, mock/offline fixtures, `.venv` Python tests, frontend build, and Chrome smoke with appropriate seed. Extend browser tests for fresh DB, asset search, data before run, saved analysis and evidence, report with missing sections, mock run and replay. Include asset-specific fixtures and partial/error cases; no reliance on external APIs for ordinary tests. API tests must cover missing DB read-only semantics, invalid params, offline remote exclusion and new data response contract. Record baseline 529 Python tests and 23 seeded browser checks; report actual new counts, warnings and regressions rather than treating baseline counts as acceptance. Preserve old saved run compatibility, plugin contract tests and evaluation tests. Run visual review at desktop and smaller widths; check readable typography, keyboard focus, loading, empty and error states, tables and charts without clipping. No unnecessary new libraries or broad rewrites; justify any added dependency.

Owner usability test: without reading code or JSON, find NVDA; identify latest available price and date; inspect a supported feature with units and provenance; read a saved thesis and disagreement; follow one evidence link; select model/horizon; knowingly launch an approved analysis; retrieve the finished report by ticker. Record blockers and decisions. Automated tests do not prove analyst usability or forecasting edge.

## 8. Implementation planning handoff

Before coding, reconcile this proposal with actual source paths and contracts. Produce `IMPLEMENTATION_PLAN.md` with R1–R4 task IDs, files, dependencies, API contracts, data/migration strategy, tests, acceptance criteria and explicit scope exclusions. Identify conflicts with AGENTS.md (its Phase 0 restriction applies to the completed audit; update checkpoint guidance only when authorised), and identify owner decisions before real execution. Keep commits small and scoped. No paid calls, live source validation, merge or feature implementation during planning. Update PROGRESS.md at implementation checkpoints after approval.
