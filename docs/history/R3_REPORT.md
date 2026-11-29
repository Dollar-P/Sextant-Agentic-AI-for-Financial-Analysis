# R3 controlled real analysis

R3 adds a managed launch and progress workflow to the asset page. The standard API and the existing mock endpoint retain mock execution. Real execution requires an explicit server opt-in, a dedicated one-worker loopback launcher, a valid preview and an explicit confirmation. This milestone is ready for owner review with fixture-based evidence. Live sources and real models were outside this verification.

## Acceptance evidence

| Task | Implementation and verification |
| --- | --- |
| R3-01 | The server supplies the execution profiles, supported pipelines, horizons, model IDs and thinking presets. Mock is the default. The initial real allowlist supports Swing through Local or Gemini using existing role defaults. Gemini requires an exact configured price entry for each model and explicit acceptance of the tracked spending stop policy. Production fixture mode disables real execution. Tests exercised disabled configurations, invalid choices, Local Scalp rejection and fixture gating. [Profile config](../../config/analysis.yaml), [Profile resolution](../../api/analysis_profiles.py). |
| R3-02 | The five-minute preview reads config and spend history without changing SQLite or contacting providers. It binds the selected provider, role models, pipeline, effective configuration and cost terms. Admission rechecks budget and config. The durable request ID and one-use preview ID block duplicate starts, including concurrent submits and exact retries after restart. The browser retains the same confirmation key if the response is lost. [Launch dialog](../../web/src/features/analysis/AnalysisLaunch.tsx), [Admission API](../../api/routes/analysis.py), [API tests](../../api/tests/test_analysis.py). |
| R3-03 | The additive `analysis_v1` migration backs up an existing database before creating `analysis_jobs`. An exclusive OS lock is shared with the real CLI. A transaction claims one durable active-job slot and allocates the run ID before the worker starts. On restart, a committed report takes precedence and other queued or running jobs become interrupted. Existing runs remain readable without backfill. Tests verified backup contents, exclusive ownership, recovery of both cases and continued access by ticker. [Job storage](../../api/analysis_jobs.py), [Execution lock](../../core/execution_lock.py). |
| R3-04 | The worker reuses the pipeline, registry, prompt versions, gateway, accounting and saved-report transaction. It runs with pinned selections, stage checkpoints and serial model calls. Cancellation is recorded before the worker stops; an admitted call can finish and is recorded when usage is available. Gemini rechecks tracked spend before each request, including probes and repairs. Automatic managed Gemini retries are disabled. Ambiguous failures stop the run and flag billing uncertainty. Tests used fake requests to exercise admission rejection, the next-call cap, cancellation with accounting and ambiguous provider failure. [Managed worker](../../api/analysis.py), [Gemini adapter](../../core/llm/providers/gemini.py), [Local adapter](../../core/llm/providers/openai_compat.py). |
| R3-05 | The progress workspace shows the current stage, analyst states, selectable completed reasoning and findings, debate turns, verdict, data issues and cancellation. It resumes buffered SSE by sequence and polls durable status independently. Completed or partial jobs open the saved report. Interrupted jobs are visible from the asset with their last stage and accounting status. Chrome injected a dropped SSE connection and reopened a recovered job by ticker. [Live workspace](../../web/src/features/analysis/AnalysisLive.tsx), [Browser checks](../../web/e2e/smoke.mjs). |
| R3-06 | The real launcher binds IPv4 loopback with one worker and proxy forwarding disabled. Preview, confirmation and cancellation require loopback client and Host, a matching Origin and no forwarding headers. The fake-adapter tests and offline Chrome harness exercise the workflow in an isolated copy. Historical report, snapshot, replay and evaluation coverage remain in the regression run. [Loopback launcher](../../scripts/serve_analysis.py), [Smoke harness](../../scripts/ui_smoke.py). |

## Design decisions and limitations

- Managed Gemini uses tracked list-price accounting for gates, regardless of the CLI budget display basis. The estimate uses the greater of recent analyst-model estimates and the configured mode baseline, weights the model role prices by planned call scope, and adds a grounding allowance when search is possible. The allowance assumes one search for every four analyst-side calls in the planning scope. A single reply can account for several searches. The estimate includes information about news, five analysts at the NVDA scope, debate, judge, probes and structured-output repair. It is a planning figure. A call already admitted can exceed the spending threshold, and provider bills can differ from recorded usage. Check any ambiguous charge before another paid run.
- The gateway records usage under the same run ID as job, snapshots and the report. The OS lock covers managed and CLI runs using that database. Separate databases and other processes that do not use this lock have independent ledgers and can spend on the same external account. Keep one active ledger per account during verification.
- On interruption, SQLite retains the last stage, known usage and source snapshot references. Transient analyst cards and SSE replay buffers last only as long as the process or buffer. A failed or interrupted job without a finalized forecast contributes no evaluation sample. A saved partial report can be opened normally; existing evaluation and exclusion rules still apply. A manual verification run is explicitly marked `smoke`.
- The real allowlist starts with the default Swing pipeline. Mock Scalp remains available, and saved BTC-USD reports still flag intraday volatility fallback. Models and pipeline choices are pinned to accepted terms. The provider can still change its implementation behind a published model ID. The Local adapter stops if a response explicitly reports a different model ID.
- Run on a trusted owner machine through its direct loopback URL. There is no authentication for remote or shared deployment and no supported reverse proxy. Production provider availability and analysis quality require owner-run validation. Forecasting and evaluation methods have no R3 change.

## Verification

| Check | Result |
| --- | --- |
| Full Python regression with `MOCK_SPEED=0` | **553 passed, 36 warnings**. Existing NumPy timedelta deprecations and optional PySocks warning. |
| Vite production build | Passed with `npm.cmd run build` from `web/`. |
| Chrome smoke | **82/82 checks**, with 14 fresh, 55 seeded and 13 managed fake-provider checks. Zero Chrome console errors and zero external browser requests. The BTC-USD fixture warning during seeding is expected. Windows can log `WinError 10054` as a deliberately dropped local SSE connection closes. |

The rendered review used Chrome at 1440 × 1120 and 390 × 900. The configuration and consent controls fit the narrow layout. Live desktop keeps analyst selection beside reasoning; narrow stacks the selection and findings. An interrupted job shows its last stage, billing status and retained evidence without requiring the event stream.

## Screenshots

| State | Desktop | Narrow |
| --- | --- | --- |
| Analysis configuration | [Desktop](../../review/r3/desktop-01-configuration.png) | [Narrow](../../review/r3/narrow-01-configuration.png) |
| Cost and confirmation | [Desktop](../../review/r3/desktop-02-cost-confirmation.png) | [Narrow](../../review/r3/narrow-02-cost-confirmation.png) |
| Live analyst findings | [Desktop](../../review/r3/desktop-03-live-analyst-results.png) | [Narrow](../../review/r3/narrow-03-live-analyst-results.png) |
| Successful completion | [Desktop](../../review/r3/desktop-04-successful-completion.png) | [Narrow](../../review/r3/narrow-04-successful-completion.png) |
| Partial failure | [Desktop](../../review/r3/desktop-05-partial-failure.png) | [Narrow](../../review/r3/narrow-05-partial-failure.png) |
| Interrupted-job recovery | [Desktop](../../review/r3/desktop-06-interrupted-recovery.png) | [Narrow](../../review/r3/narrow-06-interrupted-recovery.png) |

## Offline manual review

Run these commands from the repository root in PowerShell.

```powershell
Push-Location web
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe scripts\ui_smoke.py --managed-screenshots review/r3
.\.venv\Scripts\python.exe scripts\ui_smoke.py --serve-analysis
```

Open the printed URL and search for **NVIDIA**. Select **Run Analysis**. The Gemini fixture profile shows paid terms. The Local fixture profile with **Quick** produces a saved report and **Deep** simulates a failed valuation analyst. A seeded interrupted job is in **Analysis activity**. This review server uses a temporary database, recorded financial data and fake model replies.

## Separate live verification procedure for the owner

### 1. Market data only

Build `web/dist`. Start `uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers` in a shell with provider market data selected and a disposable SQLite development copy. Confirm `offline: false` in `/api/health`. Open **Research → NVDA** and check Yahoo Finance daily prices across two ranges, latest bar time, technicals, fundamentals, FRED and Yahoo macro observations, and news links. Record the sources, timestamps and any gaps. This step only uses market data.

### 2. Local model and one separately approved Swing analysis

Use the existing LM Studio endpoint and load the exact model configured in `LOCAL_MODEL`. Confirm the chosen server advertises the model in its model list without running inference. The planning sheet below is from local config and an empty read-only ledger. It involved no provider traffic.

| Proposed test | Exact configured model for analyst and judge | Pipeline, asset and scope | Preview estimate |
| --- | --- | --- | --- |
| Local via OpenAI-compatible LM Studio | `local:prism-ml/bonsai-27b` (sent as `prism-ml/bonsai-27b`) | `swing_default`, NVDA, 1W, Quick. Five analysts, news, three debate turns and a judge. Planning scope approximately 57 requests including repairs. | **$0 configured provider charge** |
| Gemini | `gemini-3.5-flash-lite` | `swing_default`, NVDA, 1W. Five analysts, news, three debate turns and a judge. Planning scope approximately 79 requests including repairs and up to two capability probes. Provider grounding may add charges. | **$0.4205 estimate**, **$0.5000 tracked stop before the next call**. Configured total budget at preview was **$3.0303**. |

For each real model separately, obtain a fresh preview against the selected ledger without confirming. Before asking for approval, record the provider, exact analyst and judge IDs, pipeline ID, asset, horizon, preset if any, estimated call scope, estimated cost, applicable threshold and remaining tracked budget from that preview. The live ledger can change the estimate or prevent admission.

Start the managed launcher from the repository root with your selected database and with fixture settings disabled. Use `scripts/copy_dev_db.py` if working from a development copy. Keep `LOCAL_BASE_URL` and `LOCAL_MODEL` in the environment or the ignored `.env`.

```powershell
$env:SEXTANT_DB = "data/dev.db"
$env:SEXTANT_ANALYSIS_ENABLE = "1"
.\.venv\Scripts\python.exe scripts\serve_analysis.py --port 8000
```

Once the owner approves the exact Local terms, select **Local · Swing**, **1W**, **Quick**, and **Mark as a verification run**. Confirm once and follow progress to completion or durable failure. Keep the run ID and recorded usage.

### 3. Gemini connectivity and one separately approved analysis

Configure the existing `GEMINI_API_KEY` in the secret environment and review actual pricing and quotas for that account. To make the preview available, set `SEXTANT_ANALYSIS_GEMINI_SOFT_STOP=1` on the dedicated launcher. This accepts the server's next-call stop policy. The confirmation in the browser applies to the individual run. Use the fresh quote to obtain that separate approval. The first accepted response within the approved job is the connectivity check. Select **Gemini · Swing**, **1W**, and **Mark as a verification run**, then confirm once. Check estimated and recorded spend against provider billing and investigate any unknown charge before further execution.

### 4. Genuine output persistence

For each approved job that saves a report, open the link and verify the verdict, analyst reasoning, debate where available, forecast with baselines, and source snapshots. Reload the report, restart the server and reopen it via the asset's analysis activity and ticker-filtered History. Check that the run ID and profile match the approved request, and that the `smoke` tag keeps it out of headline results. No real-model smoke has yet been executed for R3.
