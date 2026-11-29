# R4 Research Lab and Tools

**Ready for owner review on `codex/research-workspace`.** R4-01 through R4-05 and the targeted A1–A4 reliability work are implemented. The owner cancelled R3.Q. The verification used recorded market fixtures, fake providers and read-only access to the two genuine R3.V reports.

## Targeted reliability

| Task | Implementation and evidence |
| --- | --- |
| **A1 · Data semantics** | New CPI YoY observations use the reported comparison month. The value is unavailable when FRED lacks that month. The model tool supplies a null value, the requested comparison month and a missing-observation status. Asset Macro and new saved evidence explain the gap. The 2026-10 fixture now shows that October 2025 is missing. Yield and spread changes carry percentage-point units. VIX and dollar-index changes carry relative percent units. Current Technicals uses the same deterministic signal-label functions already used in model-facing indicator bundles. Historical snapshots retain the values and metadata they originally recorded. [Market data](../../core/data/__init__.py), [Macro source](../../plugins/sources/get_macro/plugin.yaml), [Market projection](../../api/market_data.py). |
| **A2 · News and Search** | The existing news source orders issuer matches first using Yahoo ticker tags, whole ticker tokens and known names. Other results stay available as market context, with original headlines, publishers, links and provider publication times where supplied. The existing model tool limit and payload budget still apply. New diagnostics distinguish configured Search path, native Search enabled, provider-reported query count, returned source references and tracked Search units. Agent evidence links still use the existing source and report records. [News source](../../plugins/sources/get_news/plugin.yaml), [Gemini adapter](../../core/llm/providers/gemini.py), [Saved report](../../web/src/features/reports/Run.tsx). |
| **A3 · Cost transparency** | The Gemini confirmation itemizes the existing $0.2000 base and $0.2205 Search allowance for the verified NVDA terms. The observed tracked median uses up to ten recent completed comparable runs, including smoke runs. The preview matches pipeline, mode and both role models. The model inventory groups by analyst model and mode. Running and saved views label tracked list-price cost. The historical Search-allowance estimate and independently billed cost have separate labels. Budget thresholds, soft-stop behavior and usage pricing stayed the same. [Preview terms](../../api/analysis_profiles.py), [Cost tracking](../../core/cost.py), [Validation comparison](MODEL_COMPARISON.md). |
| **A4 · Execution telemetry** | Future saved runs record elapsed seconds at the save stage. For accounted provider responses, existing usage rows now include request latency and operation, available cached input tokens, Search enabled, reported queries and returned source references. The job and report expose measured request, probe and repair counts, token totals and request time. A nullable column is added on the first writable SQLite open. Old databases remain readable without migration on GET, and pre-existing usage rows keep their original fields and missing values. [Pipeline timing](../../core/pipeline.py), [Usage schema](../../core/store.py), [Telemetry read model](../../api/queries.py). |

The behavior changes in `get_macro` and `get_news` are versioned at **1.1.0**, which enters experiment identity for future runs. Prompt versions, forecast algorithms, recorded experiments and outcome calculations were preserved.

## R4 acceptance

| Task | Delivered | Acceptance evidence |
| --- | --- | --- |
| **R4-01** | Research Lab History filters saved reports by ticker, UTC dates, mode, horizon, tag, provider, experiment and outcome. The saved report table shows forecast, model, recorded cost and elapsed time when available. Analysis jobs are independently filterable by asset and lifecycle status. | API coverage proves that newer excluded rows do not hide eligible rows, equal timestamps page by row ID, and an insert does not duplicate an earlier page. Chrome recovered an interrupted job with no saved report. Existing History and report deep links still work. [History routes](../../api/routes/runs.py), [History UI](../../web/src/features/lab/Runs.tsx). |
| **R4-02** | Experiment scope applies to evaluation, exclusions, pending outcomes, smoke results and saved-report lists. Outcome availability is separate from headline eligibility and job lifecycle. The UI distinguishes before target, calendar wait, data-lag window and due but unresolved. | Test coverage exercises the existing evaluator's one-day wait and four-day lag window, mock exclusion, scoped data and API parity. Evaluation refresh still rejects recorded-fixture pricing. [Read API](../../api/routes/evaluation.py), [Evaluator](../../evaluation/evaluator.py). |
| **R4-03** | Experiments compares saved model, provider, prompt, plugin and settings changes. Evaluation shows samples, intervals, paired baseline differences, smoke outcomes, and secondary model and ablation results. Scoped run drill-downs reach saved Forecast and evidence. | Chrome compared two configurations, scoped an evaluation with an illustrative outcome and checked the baseline view. The scheduled-tag display explains the need for a verified preregistered schedule. Plan v2.1 and persisted statistics remain authoritative. [Experiments](../../web/src/features/lab/Experiments.tsx), [Evaluation](../../web/src/features/lab/Evaluation.tsx), [Plan v2.1](../evaluation_plan_v2.md). |
| **R4-04** | Tools exposes the existing registry, including research methods, and the pipeline and model configuration views. Definitions expose declared inputs, outputs, parameters, assets and relationships when present. Enabled, disabled, missing configuration and rejected entries are distinguishable. | Chrome verified plugin search, source version and relationships, pipeline order and model prices. The API reuses manifests and avoids exposing absolute rejection paths and arbitrary exception values. Existing prompt creation, confirmation and activation passed in the isolated browser test. [Configuration API](../../api/routes/config.py), [Tools](../../web/src/features/plugins/Tools.tsx). |
| **R4-05** | The Lab reuses the existing evaluator and provenance. Read requests remain read-only. No report or history index was added. | Full suite, offline Chrome and genuine-report payload comparisons below. The scoped metric cell matched `build_report` for the same experiment. Lab history and evaluation tests exercised mixed samples and stable cursors. |

## Verification

- **Python:** `python -m pytest -q` passed **559 tests** in **96.02 seconds**. The 36 warnings came from NumPy/pandas timedelta deprecations through the calendar and statistics code, plus the existing urllib3 optional SOCKS dependency warning.
- **Production build:** `npm.cmd run build` passed on Windows. The final bundle was **386.27 kB JS** and **29.21 kB CSS** before gzip.
- **Chrome:** The offline smoke harness passed **96 checks** across fresh (**16**), seeded (**66**) and managed fake-provider (**14**) modes. Chrome recorded zero console errors and zero external browser requests in each mode. Fresh GETs left the configured database absent. Desktop and narrow widths were **1440 × 1120** and **390 × 900**.
- **Known fixture warning:** The BTC-USD 15m/60d fixture remains unavailable. The existing volatility fallback and its visible data-quality notice both passed the saved-report checks. [Fallback details](R1.1_REPORT.md).
- **Genuine report preservation:** Both NVDA reports opened in Chrome with the saved thesis, forecast fan and five forecast rows. A separate read-only comparison matched the full archived report, durable job and every snapshot. The Local report matched canonical SHA-256 `2a58909e2d47c3e604526949dfad1481cb46083a8f6b70862727cf2c6082cf5c` across 24 snapshots. Gemini matched `30d5609f7a02f7a2b3555b6ca0f9b86d5116ce7ff7566fea390ee661516e9423` across 15. The comparison database hash stayed unchanged. [Saved Local evidence](R3_VALIDATION.md), [Saved Gemini evidence](R3_VALIDATION.md).
- **Read timing:** Fifteen warm in-process API requests per route used a disposable copy with two genuine smoke runs and 1,500 synthetic mixed-tag history rows. Median elapsed time was **16.12 ms** for 30 newest runs, **15.35 ms** for filtered history, **37.03 ms** for evaluation and **19.86 ms** for the genuine Gemini report. This measures local reads on a lightly evaluated store. It supports the current query approach before adding indexes or precomputed views.

## Chrome captures

Fixture captures illustrate the interface and eligibility states. The illustrative evaluation outcome is synthetic. The linked genuine captures render the original R3.V responses and are kept locally for owner review.

| View | Desktop | Narrow |
| --- | --- | --- |
| Filtered Research Lab History | [History](../../review/r4/r4-desktop-history.png) | [History](../../review/r4/r4-narrow-history.png) |
| Genuine Local and Gemini smoke history | [Smoke history](../../review/r4/genuine-history.png) | [Smoke history](../../review/r4/genuine-narrow-history.png) |
| Interrupted analysis job | [Jobs](../../review/r4/r4-desktop-job-history.png) | [Jobs](../../review/r4/r4-narrow-job-history.png) |
| Experiment comparison | [Compare](../../review/r4/r4-desktop-experiment-comparison.png) | [Compare](../../review/r4/r4-narrow-experiment-comparison.png) |
| Genuine Local and Gemini experiment comparison | [Compare providers](../../review/r4/genuine-experiment-comparison.png) | [Compare providers](../../review/r4/genuine-narrow-experiment-comparison.png) |
| Scoped evaluation and baselines | [Evaluation](../../review/r4/r4-desktop-evaluation.png) | [Evaluation](../../review/r4/r4-narrow-evaluation.png) |
| Plugin inventory | [Tools](../../review/r4/r4-desktop-plugin-inventory.png) | [Tools](../../review/r4/r4-narrow-plugin-inventory.png) |
| Pipeline stages | [Pipelines](../../review/r4/r4-desktop-pipelines.png) | [Pipelines](../../review/r4/r4-narrow-pipelines.png) |
| Model profiles and list prices | [Models](../../review/r4/r4-desktop-models-and-costs.png) | [Models](../../review/r4/r4-narrow-models-and-costs.png) |
| Gemini cost confirmation | [Preview](../../review/r4/r4-desktop-cost-confirmation.png) | [Preview](../../review/r4/r4-narrow-cost-confirmation.png) |
| Observed cost with one genuine Gemini sample | [Model history](../../review/r4/genuine-history-model-cost.png) | [Model history](../../review/r4/genuine-narrow-model-cost.png) |
| Missing CPI and rate-change units | [Macro](../../review/r4/r4-desktop-04-macro.png) | [Macro](../../review/r4/r4-narrow-04-macro.png) |
| Issuer news and context | [News](../../review/r4/r4-desktop-05-news.png) | [News](../../review/r4/r4-narrow-05-news.png) |

The genuine historical reports also reopened in the current reader. [Local Overview](../../review/r4/genuine-local-overview.png), [Gemini Overview](../../review/r4/genuine-gemini-overview.png).

## Manual review

1. Run `npm.cmd run build` from `web/`. From the repository root, start `.venv\Scripts\python.exe scripts\ui_smoke.py --serve` and open the printed loopback URL.
2. In **Research Lab**, try `/runs?ticker=NVDA`, apply **Sample → Headline eligible**, then open **Experiments** and compare two rows. In **Evaluation**, choose **Illustrative evaluation sample** and inspect the paired baselines, sample size and rules disclosure.
3. In **Tools**, search for **US macro snapshot**. Review its source version, supported assets and relationships, then open **Pipelines**, **Models and costs**, and the separate prompt editor.
4. Open NVDA **Macro** and **News**. Check the missing CPI comparison month, signed percent and percentage-point changes, dates and original article links.
5. To review managed status and the price itemization, start `scripts/ui_smoke.py --serve-analysis` instead, using the same Python environment. The harness runs fake adapters. On NVDA, select Gemini and open **Preview analysis**. In Research Lab, open **Analysis jobs** and filter **Interrupted**.
6. To review the genuine reports, follow the offline startup instructions and saved report URLs in [MODEL_COMPARISON.md](MODEL_COMPARISON.md#preserved-reports-and-chrome-review). Use the standard mock-only API with the existing comparison backup.

## Limits

- News matching is a deterministic heuristic. A ticker tag or headline can match without making a story materially relevant. Original links and context remain available.
- The request counts and latencies cover accounted responses at the provider-adapter boundary. Internal SDK retry attempts and failed network calls without a response have no usage rows. Some providers omit cache or usage fields. Historical elapsed times and per-request latencies remain unfilled where absent.
- Small historical cost samples are descriptive. Provider billing, credits, tier and taxes remain outside the application. The conservative estimate still governs admission.
- Saved outcomes retain price and evaluation time. Past evaluation rows lack the exact outcome-bar snapshot. Scheduled-tag records carry no independently verified timetable. The Lab does not infer predictive quality from smoke runs or small samples.
- The recent managed-job list displays up to 100 entries per state and ticker filter. Wide metric tables scroll within their own regions on narrow screens.

The repository remains at the R4 owner-review checkpoint.
