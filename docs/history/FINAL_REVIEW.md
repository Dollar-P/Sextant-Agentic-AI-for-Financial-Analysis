# Sextant final release checkpoint

The owner approved the original redesign, the targeted reliability improvements and both real-provider workflows. The release is on `codex/research-workspace` for owner review. R3.Q was cancelled. This checkpoint packages the approved work and documentation for regular personal research.

## Completed milestones

| Milestone | Shipped |
| --- | --- |
| Phase 0 | Repository and product audit, agent instructions and implementation plan. [Audit](AUDIT.md), [Plan](../plans/IMPLEMENTATION_PLAN.md). |
| R1 and R1.1 | Saved report reader with an asset context, selectable analysts, debate, model-reported confidence, forecast distribution and original evidence. [R1](R1_REPORT.md), [R1.1](R1.1_REPORT.md). |
| R2 | Asset discovery and a current-data workspace with charts, technicals, fundamentals, macro data and news before running analysis. [R2](R2_REPORT.md). |
| R3 and R3.V | Managed Local and Gemini Swing workflows, bound consent, durable status and recovery, plus the approved NVDA live validation and comparison. [R3](R3_REPORT.md), [Live validation](R3_VALIDATION.md), [Model comparison](MODEL_COMPARISON.md). |
| A1–A4 and R4 | Clearer macro semantics and news relevance, cost and telemetry, filterable Research Lab, scoped evaluation and read-only Tools. [R4](R4_REPORT.md). |
| Final checkpoint | Practical startup, research and plugin guides for the verified implementation. [README](../../README.md), [Research Guide](../guides/RESEARCH_GUIDE.md), [Plugin Guide](../guides/PLUGIN_GUIDE.md). |

The personal workflow is **Research → asset data → Run Analysis → preview and consent → follow progress → saved report → Research Lab**. The standard API can show current data and save scripted mock reports. The managed, loopback-only launcher adds the server-approved Local and Gemini profiles. **Tools** shows registered definitions and pricing, with a separate versioned prompt editor.

## Start the app on Windows

Install Python ≥3.11 and a Node version accepted by the frontend lockfile (Node 20.19+ in the 20 series, or ≥22.12). Run from the repository root in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,api]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Push-Location web
npm.cmd ci
npm.cmd run build
Pop-Location
```

**Offline demonstration.** Run `.venv\Scripts\python.exe scripts\ui_smoke.py --serve` from the root and open the printed loopback URL. The copied app uses recorded market data, a seeded demo ledger and the scripted mock. Google Chrome is required for automated browser checks. The standard development API entry point is `uvicorn api.main:app`. It remains mock-only for analysis and can be paired with Vite. [Offline harness](../../scripts/ui_smoke.py), [Development guide](../../README.md#choose-how-to-start-sextant).

**Managed personal research.** Stop any previous server using that port and remove any fixture override in the environment or `.env`. Set the exact LM Studio endpoint and model ID in the ignored `.env` if using Local. The commands below enable Local through the dedicated launcher and keep Gemini disabled by default.

```powershell
$env:SEXTANT_DB = "data/research.db"
$env:SEXTANT_OFFLINE = "0"
$env:SEXTANT_ANALYSIS_ENABLE = "1"
$env:SEXTANT_ANALYSIS_GEMINI_SOFT_STOP = "0"
.venv\Scripts\python.exe scripts\serve_analysis.py --port 8000
```

Open [the local app](http://127.0.0.1:8000) and confirm `offline: false` at [the health endpoint](http://127.0.0.1:8000/api/health). To make Gemini available, configure `GEMINI_API_KEY` privately, verify exact model IDs and priced entries, set `SEXTANT_ANALYSIS_GEMINI_SOFT_STOP=1` and restart the same launcher. Review and approve the individual run from the in-app preview. Managed real profiles ship with Swing 1W, 1M and 3M. [Local configuration](../../README.md#local-via-lm-studio), [Gemini configuration](../../README.md#gemini), [Profiles](../../config/analysis.yaml).

## Verification

| Check | Result |
| --- | --- |
| Full Python suite | **559 passed**, **36 warnings**, **101.78 s**. Warnings were NumPy timedelta deprecations in calendar and statistics paths and the optional urllib3/PySocks dependency warning. |
| Production frontend | `npm.cmd run build` passed using Python 3.13.11, Node 22.14.0 and the installed locked frontend dependencies. The output was 386.27 kB JS and 29.21 kB CSS before gzip. |
| Offline Chrome | **96/96** checks, including 16 fresh, 66 seeded and 14 managed fake-provider checks. Zero Chrome console errors or external requests. A transient Windows connection reset appeared in the first harness server log and did not recur on the passing repeat. The known missing BTC-USD 15m fixture and visible volatility fallback remain covered. |
| Managed startup | The documented launcher returned healthy status and exposed Local with Gemini disabled on an isolated database. Verification read health and options only. |
| User guide examples | Offline CLI produced an NVDA mock report and baselines at $0.00 in a disposable ledger. The feature-ablation example ran both Quant Only variants on the same 219 fixture decision points. These are demonstration data. |
| Plugin discovery | The release registry loaded 56 plugins and one method card with zero rejected definitions. |
| Historical compatibility | Read-only API comparison matched the genuine Local and Gemini run reports, experiment definitions, job records and all **39 snapshots** against the R3.V archives. The existing SQLite backup remained byte-identical. |

The checkpoint uses recorded fixtures and fake providers. The earlier R3.V run evidence supplies the real-inference results. Existing forecasts, prompt versions, saved experiments and v2.1 rules retain their original definitions. The A4 upgrade adds a nullable telemetry field on a writable SQLite open, leaving old rows intact. [R4 acceptance evidence](R4_REPORT.md), [Evaluation plan v2.1](../evaluation_plan_v2.md).

## Repository and publication

The redesign history contains `ff0242b` (R1), `67b456a` (R1.1), `7619724` (R2), `e21e92d` (R3) and `5b48c08` (approved R4 and A1–A4). The release documentation is a separate commit on the same branch. The local `main` reference remained at `f44c58d`. The checkpoint stays local for owner review.

The index review checked staged file paths and contents for actual local credential matches and known secret formats. The committed `.env.example` has empty credential fields. SQLite databases, `.env`, the owner review ZIP, genuine screenshots and raw validation exports remain local and ignored. The R4 commit includes 20 offline review captures. Validation documents identify which links require the local owner artifacts. [Local exclusions](../../.gitignore), [Offline captures](R4_REPORT.md#chrome-captures).

## Known limitations and deferred work

- **Evidence varies by feed.** Vendor fundamentals may lack periods or timestamps, and article matching is heuristic. New CPI YoY values require the comparison month's observation. Daily bar timestamps and provider freshness need to be interpreted in context. The saved BTC intraday fallback remains visible.
- **Reasoning requires inspection.** Saved analyst and judge prose can misread units, indicators or dates. Model confidence is separate from forecast probability. One live comparison per provider is exploratory and cannot establish forecasting performance.
- **Scoring remains exploratory.** Plan v2.1 has no implemented confirmatory schedule. Saved outcomes retain price and evaluation time with limited exact bar provenance. Point-in-time price and indicator tooling and a deterministic Python backtester exist. Managed exact-evidence replay, full historical vintages and a model backtest UI are deferred.
- **Operational scope is single owner.** Provider billing import, full SDK retry visibility and historical telemetry backfill are unavailable. Managed Gemini admission uses a conservative tracked estimate and an in-flight call can exceed the soft stop. Plugin mutation, a visual pipeline builder, portfolio features and trading are outside the shipped redesign.

## Future research directions

1. Start with a written question, explicit horizon and verified source timestamps. Record missing observations and test whether the thesis changes when a disputed input is removed.
2. Use deterministic ablations and paired baseline assessments first. Preserve the same observations and decision points, report sample counts and intervals, and reserve later data for out-of-sample checks.
3. If real model comparisons receive separate approval, match the evidence sets as closely as possible and record differences in Search, prompt version, tool availability, clock and seed. Use the same baseline and a predefined claim checklist.
4. If a future confirmatory program is approved, define the next evaluation plan, timing, eligibility and budget before collecting its first run.

See the [Research Guide](../guides/RESEARCH_GUIDE.md) for implementation boundaries and reproducible workflows.
