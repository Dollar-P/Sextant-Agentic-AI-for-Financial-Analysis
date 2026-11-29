# R3.V Local and Gemini comparison

The local validation captures, SQLite backups and raw exports referenced below are historical filenames from the original review. They are excluded from the source archive.

**28 November 2026 · Chrome and persisted output verified.** One owner-approved Gemini NVDA run completed with all five analysts, three debate turns and a judge. It made **15 requests in 28.0 seconds** and tracked **$0.0246986** at list price against a **$0.4205** preview. Gemini correctly handled the VIX change and the price-to-target relationship that Local misread. Its judge still based the thesis in part on calling RSI 38.1 oversold, and the bull used a longer-horizon analyst target to support a one-week rally. One run per model with different news and provider behavior supports an exploratory review of these outputs. Model rankings, forecast calibration and predictive performance remain unestablished.

The linked genuine captures, full raw evidence and databases are preserved for owner review in the local workspace. The release commit includes the comparison and its methodology.

## Configuration and input comparison

| Term | Local | Gemini |
| --- | --- | --- |
| Run | `c972a57c80d145a8807a112e017ba2bd` | `7fc514d16fb04862aecf4972d24588cb` |
| Provider and both role models | LM Studio, `prism-ml/bonsai-27b` | Google Gemini Developer API, `gemini-3.5-flash-lite` |
| Execution profile | Local Quick, reasoning effort none | `gemini-swing`, low thinking for analysts and debate, medium for judge |
| Pipeline, asset, horizon, tag | `swing_default`, NVDA, 1W, `smoke` | Same |
| Run started (UTC) | 12:43:25.836 | 13:37:36.602 |
| Saved price and latest daily bar timestamp | $150.490005, 27 November 05:00 UTC | Same |
| Volatility per daily step | 0.03171747269945008 | 0.03171746984622514 |
| News path | `news_web` with a shared brief and two application web searches through a Bing RSS-backed source | `grounded` capability accepted, no shared brief, three calls to the ordinary news tool and zero provider-reported Search queries |
| Saved evidence | 24 snapshots | 15 snapshots |

- The saved pipeline definition, settings, ordered plugin configurations, prompt references and temperature match. Aggregation, forecasting and evaluation code stayed unchanged. Both price and volatility snapshots used 251 daily bars over one year. Snapshot payloads match for fundamentals (Gemini #29, Local #9), macro (#36, #16), sentiment (#39, #22/#24), one-month history (#31/#38, #14/#23), and the common indicator window (#32, #11/#12). Gemini's additional indicator request used a different window (#33). The comparison checks inner data separately from retrieval timestamps. Local evidence (`review/r3-validation/genuine/nvda-local-smoke-evidence.json`), Gemini snapshot matches and complete payloads (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).
- The managed path read live data, and its request contract has no historical cutoff or saved-input replay selection. The runs started 54 minutes apart. News payloads differ and include later stories in Gemini. The models chose different tool requests, and Gemini's successful search-plus-functions probe selected a path that skipped the Local-style shared brief. The matching source payloads therefore establish partial input equivalence. Simulation seeds and target timestamps also differed. [Managed selection contract](../../api/analysis_profiles.py), [News mode selection](../../core/stages/__init__.py).
- A Gemini model metadata request before approval returned HTTP 200, listed `generateContent`, and reported version `3.5-flash-lite-07-2026`. The fresh in-app preview confirmed both models, scope and budget after approval. Chrome submitted one confirmation to the managed loopback server on a disposable SQLite copy of the Local database. All 15 generation responses reported `gemini-3.5-flash-lite`. Validation instrumentation observed the application and SDK HTTP boundaries and recorded timings and usage fields without changing requests or capturing prompt bodies or raw inference transcripts. [Gemini Models API](https://aistudio.google.com/api-reference/models/get-model), Approved Chrome preview (`review/r3-validation/gemini/01-approved-preview.png`).

## Execution and efficiency

| Measure | Local | Gemini |
| --- | ---: | ---: |
| Planned requests | About 57 | About 79 |
| Actual inference HTTP requests | 27, all HTTP 200 | 15, all HTTP 200 |
| Capability probes / repairs | 0 / 0 | 1 / 0 |
| Structured-output failures | 0 | 0 |
| Proposed / executed application tool calls | 27 / 20 | 11 / 11 |
| Failed executed tools | 0 | 0 |
| Application web searches / provider-reported Google Search queries | 2 / n/a | 0 / 0 |
| Provider-reported input / output tokens | 79,480 / 4,386 | 34,862 / 3,569 |
| Reported reasoning tokens | 0 tracked, Quick disables reasoning effort | 2,127, from the bear rebuttal and judge |
| Reported cached input tokens | Unavailable | Field absent in all 15 responses |
| Total elapsed / summed model request time | 669.681 s / 663.3 s | 27.996 s / 25.211 s |
| Analyst and debate coverage | 5/5, three debate turns and judge | 5/5, three debate turns and judge |
| Stage errors / saved report flags | 0 / 0 | 0 / 1, Business `unverified_numbers` |
| Tracked provider cost | $0.00 | $0.0246986 |

Gemini reported 40,558 total tokens. The response metadata adds up exactly to 34,862 prompt, 3,569 candidate and 2,127 thinking tokens. Google Search was enabled on seven requests, including the capability probe and both turns of Business, Macro and Market sentiment. There were zero grounding chunks, zero search queries in the grounding metadata or server-tool parts, and zero tracked searches. The probe demonstrated support for the combined request configuration. The only saved news source used in that run was the ordinary issuer feed. Gemini telemetry and SSE evidence (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`), [Gemini provider adapter](../../core/llm/providers/gemini.py).

Gemini executed three news, two fundamentals, two indicator, two price-history, one macro and one sentiment call. Exact argument repeats were the same NVDA news request three times, NVDA fundamentals twice and one-month daily price history twice. Those groups account for four repeated executions beyond the first request, across analysts. Local suppressed seven proposals, including repeated tool-selection sequences, and executed the same sentiment request twice within one analyst. It also requested progressively smaller subsets of the same macro news and repeated several data requests across analysts. Tool invocations and saved snapshots measure work at the application boundary. Cache-served calls can share upstream data. [Local tool execution details](R3_VALIDATION.md#tool-work-and-repetition), Gemini tool counts and arguments (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).

| Role | Local requests | Local model / analyst elapsed (s) | Gemini requests | Gemini model / analyst elapsed (s) | Gemini tracked USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Capability probe | 0 | — | 1 | 0.647 / — | 0.0000154 |
| Shared news researcher | 4 | 68.3 / — | 0 | — | 0 |
| Business | 3 | 78.9 / 79.1 | 2 | 2.773 / 3.259 | 0.0026925 |
| Technical | 3 | 82.7 / 83.0 | 2 | 2.796 / 3.168 | 0.0029067 |
| Valuation | 4 | 106.1 / 106.4 | 2 | 2.587 / 2.738 | 0.0029547 |
| Macro | 5 | 99.5 / 99.6 | 2 | 2.481 / 2.613 | 0.0021279 |
| Market sentiment | 4 | 114.0 / 114.2 | 2 | 2.984 / 3.144 | 0.0031024 |
| Bull opening | 1 | 21.0 / — | 1 | 1.540 / — | 0.0010902 |
| Bear rebuttal | 1 | 25.9 / — | 1 | 3.418 / — | 0.0035250 |
| Bull reply | 1 | 23.6 / — | 1 | 1.369 / — | 0.0011439 |
| Judge | 1 | 43.4 / — | 1 | 4.615 / — | 0.0051399 |

Analyst elapsed times come from stage events, and model times are summed request round trips. Both saved run records hold `elapsed_s: 0.0` and null usage-row latencies. Job timestamps and the request captures supplied the measured figures above. The elapsed comparison includes the Local hardware, both adapters, different numbers of tool loops and the extra Local news stage. [Local request and stage timing](R3_VALIDATION.md#execution-and-coverage), Gemini timing evidence (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).

## Preview, tracked cost and billing

The fresh preview applied the approved **$0.50 tracked run soft stop** and **$3.0303 global tracked remaining** (฿100 at ฿33/USD) in the comparison ledger. That ledger held the free Local run and zero prior Gemini usage. The project documents **$0.1349** of earlier paid smoke spend outside this ledger. If that is part of the same budget, the documented project-wide headroom was **$2.8954 before** and **$2.8707 after** the Gemini run, before any other unrecorded charges. The isolated ledger had **$3.0056** remaining after the run. Sextant checks tracked run and global spend before admitting further calls, including probes and repairs. An in-flight call may push tracked spend over the soft stop when it returns. This job never approached that threshold. [Historical smoke spend](PROGRESS.md#paid-smoke-runs-approved-tagged-smoke-no-verdict), [Budget checks](../../core/cost.py), [Gemini call gate](../../core/llm/providers/gemini.py).

| Gemini model and operation | Requests | Input | Output | Thinking | Search queries | Tracked USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-3.5-flash-lite`, capability probe | 1 | 43 | 1 | 0 | 0 | 0.0000154 |
| `gemini-3.5-flash-lite`, ordinary generation | 14 | 34,819 | 3,568 | 2,127 | 0 | 0.0246832 |
| Repair or retry | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **15** | **34,862** | **3,569** | **2,127** | **0** | **0.0246986** |

The configured rates match Google's published paid rates. Applying $0.30 per million input tokens gives **$0.0104586**, and $2.50 per million output tokens gives **$0.0089225** for candidates and **$0.0053175** for thinking. At $0.014 per billable Search query, the observed Search component was **$0.00**. All 15 responses reconciled to 15 SQLite accounting rows. No cache discount can be inferred from the response metadata. [Google model pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite), [Configured rates](../../config/models.yaml), Per-request usage and charges (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).

| Preview component | Estimate | Tracked | Difference |
| --- | ---: | ---: | ---: |
| Base | $0.2000 | $0.0246986 | $0.1753014 |
| Search allowance | $0.2205 | $0.0000000 | $0.2205000 |
| **Total** | **$0.4205** | **$0.0246986** | **$0.3958014** |

Tracked cost was **94.13% below** the quote, which was about **17.0 times** tracked cost. The pricing math reconciles. The difference comes from the preview's $0.20 configured base floor for Swing and its Search assumption. The planner counted 63 possible analyst, news and probe calls plus 16 debate and judge calls, including available extra tool turns and repairs. It added Search at one billable query per four analyst-side planning calls, or 15.75 queries at list price. The first probe succeeded, the shared brief was skipped, each analyst finished in two calls, and debate and judge each took one call per turn. No repair or Search charges materialized. The Search figure was a planning allowance and the call total a planning scope. Neither is a measured usage rate or guaranteed spending ceiling. [Preview calculation](../../api/analysis_profiles.py), [Historical estimate and mode defaults](../../core/cost.py).

**Independently billed cost remains unverified.** The configured credential was verified for generation. The local Cloud CLI has a selected project and active identity, but no verified association between that project, the run credential and an accessible billing report or export was established. The saved `cost_actual_usd` is Sextant's estimate after its local Search allowance and equals list-price tracking here because Search usage was zero. It does not establish any entitlement, negotiated rate, credit, tax, invoice amount or free-tier status. Google also documents that AI Studio costs can appear in Cloud Billing after a reporting delay. [Sextant cost accounting](../../core/cost.py), [Google Cloud Billing reporting and delay](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-tables/detailed-usage).

## Financial reasoning and evidence

Snapshot numbers refer to objects in the complete report archives. The distinction between an evidence error and an interpretation matters here. The direction of a signed change, a denominator, a measurement period and whether a threshold was already breached are checkable. Whether a fading selloff warrants a tactical rebound thesis is an interpretation whose assumptions can be compared. Local report and snapshots (`review/r3-validation/genuine/nvda-local-smoke-evidence.json`), Gemini report and snapshots (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).

| Check | Local | Gemini and evidence |
| --- | --- | --- |
| **VIX sign** | Macro read **+38.43%** over one month as contraction. Both bull turns carried that interpretation forward. | Macro and the bear correctly described an increase to **23.81**. The judge retained elevated VIX as a risk. Identical relevant macro readings. Local #16, Gemini #36. |
| **Target ratio and upside** | Business treated **61.09%** as the fraction of the mean target reached. Valuation got the upside relationship right. Both bull turns reused the Business error. | Business and Valuation used **61.09% upside** correctly from **$150.49** to **$242.43**. Price divided by target is about **62.08%**. The bull's arithmetic was correct, but it overstated what this target supports over a week. The Gemini verdict left the target out. Local #9, Gemini #29 and saved target feature. |
| **Percentage points** | Macro reported the nominal 10-year yield change of **−0.15 percentage points** as **−0.15%**. | Macro used **+0.07 pp** for the real yield correctly. It wrote that the nominal yield was “down -0.15” without a unit, leaving that line ambiguous. Local #16, Gemini #36. |
| **YoY versus YTD** | The shared brief reported “year to October” as year-to-date for a Fed-preferred inflation measure. | No equivalent Gemini claim or shared brief. This run does not show how Gemini would interpret the original snippet. Local search #4 and its shared brief. The separate CPI quality issue below affected both inputs. |
| **Death-cross rule** | Technical made a close above SMA20 an invalidation of the death-cross regime, which uses SMA50 versus SMA200. | Technical put **$169.32** above price as an invalidation level for its own view, with no assertion that crossing SMA20 changes the regime. Both latest indicator readings put SMA50 **$202.28** below SMA200 **$202.43**. Local #11, Gemini #32. [Signal classifier](../../plugins/features/signal_labels/algo.py). |
| **RSI interpretation** | Market sentiment described **38.1** as oversold. Technical and the judge gave it bearish context. | Technical and the bear called it bearish, which matches the saved label. Market sentiment used “oversold-to-neutral” and “oversold,” both bull turns used oversold framing, and the judge used it in the headline, summary and thesis. The conventional oversold threshold is 30, and the reports stated no alternate threshold. Local #11/#24, Gemini #32/#39. [Fidelity RSI reference](https://www.fidelity.com/viewpoints/active-investor/how-to-use-RSI). |
| **Catalyst date** | The judge assigned **4 December** to congressional hearings, beyond what the saved brief's “next week” established. The separately reviewed publisher listed 1 and 3 December appearances. | Business cited a headline mentioning Capitol Hill. No Gemini output supplied a specific hearing date, and the judge saved zero catalysts. No evidence of equivalent date verification. Gemini #30, Local brief and [publisher coverage](https://stocktwits.com/news-articles/markets/equity/jensen-huang-returns-to-nvidia-musk-says-the-mistake-has-been-corrected-and-trump-weighs-in-mag-7-voices-this-week/cNRRyycR9nP). |
| **Already-satisfied invalidation** | Macro used a close below SMA50 while the recorded **$150.49** was already below **$202.28**. The Local judge's above-SMA50 and RSI-above-50 condition remained open. | Observable thresholds remained open at the recorded input. Judge and several analysts used a break or close below **$124.50**, Technical a close above **$169.32**, and Macro VIX above **30** from **23.81**. Macro's sudden real-yield rise remained undefined. The judge's price stop was **17.27%** below input and below the saved one-week P10. Gemini #25/#32/#36. |
| **New volume and interest overreach** | The Local judge centered on technical and political risk and did not make the same institutional-volume inference. | The judge inferred weak institutional conviction from **−0.91** volume z-score, which shows below-average activity while the saved state is **normal**. The inputs identify no participant composition. Business also inferred institutional attention from the retained headlines, which directly support only retail watchlist interest and a Capitol Hill mention. Gemini #30/#32 and the judge's risks. |

Business revenue growth **103.2% YoY**, earnings growth **107.7% YoY**, gross margin **74.92%**, net margin **62.53%**, ROE **117.36%** and **$99.24B** free cash flow reconcile to Gemini #29 at reported precision. Its saved `unverified_numbers` flag contains no offending value. The check searches for matching numbers in tool text and injected features, can match either sign, and does not test the assertion connecting those values. The flag alone gives no basis to reject those verified figures. Other claims in the table propagated without flags. [Number-check implementation](../../plugins/checks/unverified_numbers/algo.py), Gemini Business and event evidence (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`).

### Data-quality findings shared across the comparison

- **CPI interpolation.** Both macro payloads contain **3.95% CPI YoY** as of October 2026 with no approximation flag. FRED's October 2025 index is blank. Sextant estimated **324.654** from adjacent months and compared October 2026's **337.476** against it. Local used the number and called inflation stable without an available trend series. Gemini's Macro report omitted CPI. This source issue is separate from the Local brief's confusion of YoY with YTD. The Gemini Evidence view reproduces the unlabeled figure and bare nominal-rate change. [Live CPI cross-check](R3_VALIDATION.md#macro-sources-and-units), [FRED series observations](https://fred.stlouisfed.org/data/CPIAUCSL), Gemini evidence screenshot (`review/r3-validation/gemini/10-saved-evidence.png`).
- **Issuer news relevance.** Gemini's same six headlines were saved three times in #30/#35/#37. Two explicitly mentioned Nvidia or its CEO. The other four concerned Textron, NuScale, dividend income and Walmart. Gemini used the relevant headlines while its claims about investor interest still went beyond the evidence. Local's issuer feed also contained irrelevant stories. Its generated brief dropped unrelated issuer stories then introduced two gold items from broader web searches. A capable provider cannot restore source evidence that was absent or irrelevant. [Local news findings](R3_VALIDATION.md#evidence-and-numerical-consistency), Both news payloads and provenance (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`), Local news snapshots (`review/r3-validation/genuine/nvda-local-smoke-evidence.json`).

### Thesis, disagreement and debate

| Analyst | Local score / reported confidence | Gemini score / reported confidence |
| --- | ---: | ---: |
| Business | +0.65 / 82% | +0.30 / 80% |
| Technical | −0.45 / 72% | −0.20 / 70% |
| Valuation | −0.35 / 72% | +0.10 / 60% |
| Macro | +0.35 / 72% | +0.10 / 50% |
| Market sentiment | −0.45 / 65% | +0.20 / 60% |
| Weighted score, judge adjustment and final | +0.0013, −0.15, **−0.1487** | +0.1315, 0.00, **+0.1315** |
| Judge's reported confidence | **42%** | **60%** |

- Gemini's Valuation analyst explicitly separated favorable valuation from a modest one-week edge. Its bear case used concrete one-month losses, the SMA gap and rising VIX and dollar to challenge the rebound. The bull reply acknowledged the trend and VIX, but kept both its strong weekly rally framing and the implied target upside. The bear labeled RSI correctly without directly challenging the bull's oversold premise. The judge repeated that premise while tempering the expected strength of the rebound. Local's debate expressed stronger disagreement in the scores and its judge gave more weight to immediate technical and political risk. Both debates passed errors forward despite genuine opposition.
- The Gemini verdict gives an understandable tactical relief-bounce thesis and identifies downside risks from weak trend, volatility and dollar strength. The RSI error weakens its stated basis. The **$124.50** condition is concrete but distant for one week, and there is no saved dated catalyst. Local's verdict has a closer, multi-condition invalidation and a clearer fundamental-versus-near-term framing, while relying on an unsupported event date and a partly misleading account of macro support. Which directional interpretation is better remains an open empirical question. Local debate and verdict (`review/r3-validation/genuine/17-saved-debate.png`), Gemini debate and verdict (`review/r3-validation/gemini/08-saved-debate.png`).

## Forecasts and baselines

Both runs used the same five daily simulation steps, $150.490005 input, essentially identical volatility and unchanged forecasters and evaluation rules. The Local seed was `1031370298` and Gemini's was `627486593`. Stored targets were 5 December 2026 at 12:43:25 and 13:37:36 UTC respectively. The primary forecaster incorporates the final score and a per-run random seed, so the small shift reflects both. The baseline figures matched at the precision shown. Median changes below measure the median price relative to the recorded input. The models' 42% and 60% reported confidence values are separate from forecast estimated P(up).

| Forecast | Local P10 / P50 / P90 (USD) | Gemini P10 / P50 / P90 (USD) | Local / Gemini estimated P(up) | Local / Gemini median change |
| --- | --- | --- | ---: | ---: |
| Monte Carlo primary | 136.76 / 149.66 / 164.07 | 137.91 / 151.09 / 165.53 | 46.79% / 51.97% | −0.55% / +0.40% |
| Random walk | 137.42 / 150.49 / 164.81 | 137.42 / 150.49 / 164.81 | 50.00% / 50.00% | 0.00% / 0.00% |
| Momentum | 135.00 / 147.85 / 161.91 | 135.00 / 147.85 / 161.91 | 40.13% / 40.13% | −1.76% / −1.76% |
| SMA trend | 135.00 / 147.85 / 161.91 | 135.00 / 147.85 / 161.91 | 40.13% / 40.13% | −1.76% / −1.76% |
| Quant only | 133.33 / 146.02 / 159.92 | 133.33 / 146.02 / 159.92 | 33.54% / 33.54% | −2.97% / −2.97% |

Both primary medians are near the input relative to their broad P10–P90 ranges. Both are unevaluated, and their `smoke` tags exclude them from headline statistics. Local forecast (`review/r3-validation/genuine/18-saved-forecast.png`), Gemini forecast (`review/r3-validation/gemini/09-saved-forecast.png`), [Evaluation plan](../evaluation_plan_v2.md).

## Preserved reports and Chrome review

The standard managed server reopened the same database after restart with real execution disabled. The Gemini job remained Completed and both runs were reachable through NVDA job history. The old live event stream was gone, and the canonical saved Gemini job, report and 15 snapshots matched across restart with SHA-256 `30d5609f7a02f7a2b3555b6ca0f9b86d5116ce7ff7566fea390ee661516e9423`. The separate SQLite comparison backup passed `PRAGMA quick_check`. Chrome reopened the five analysts, debate, forecast and evidence via GET, with zero page errors and no horizontal overflow at 390 px for Overview.

- **Gemini** · Full saved report, 15 snapshots, request telemetry and original captured events (`review/r3-validation/gemini/nvda-gemini-smoke-evidence.json`), Gemini and Local comparison SQLite backup (`data/r3-validation-gemini-7fc514d1.db`).
- **Local** · Full saved report, 24 snapshots and request telemetry (`review/r3-validation/genuine/nvda-local-smoke-evidence.json`), Original Local SQLite backup (`data/r3-validation-nvda-c972a57c.db`), [Local validation and Chrome captures](R3_VALIDATION.md#preserved-report-and-restart-verification).

To review both saved reports in Sextant, run the standard mock-only API from the repository root after building the frontend.

```powershell
$env:SEXTANT_DB = "data/r3-validation-gemini-7fc514d1.db"
$env:SEXTANT_OFFLINE = "1"
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8766
```

Open the [saved Local report](http://127.0.0.1:8766/run/c972a57c80d145a8807a112e017ba2bd) and [saved Gemini report](http://127.0.0.1:8766/run/7fc514d16fb04862aecf4972d24588cb). The JSON archives also contain both original report texts and evidence for review without a running application.

| Genuine Gemini Chrome view | Screenshot |
| --- | --- |
| Preview and live job | Approved cost preview (`review/r3-validation/gemini/01-approved-preview.png`) · Live analyst (`review/r3-validation/gemini/02-live-analyst.png`) · Live debate (`review/r3-validation/gemini/03-live-debate.png`) · Completed job (`review/r3-validation/gemini/04-terminal-job.png`) |
| Reopened after restart | Durable job (`review/r3-validation/gemini/05-reopened-job.png`) · Overview (`review/r3-validation/gemini/06-saved-overview.png`) · 390 px Overview (`review/r3-validation/gemini/11-narrow-overview.png`) |
| Saved analysts | Business (`review/r3-validation/gemini/07-analyst-business.png`) · Technical (`review/r3-validation/gemini/07-analyst-technical.png`) · Valuation (`review/r3-validation/gemini/07-analyst-valuation.png`) · Macro (`review/r3-validation/gemini/07-analyst-macro.png`) · Market sentiment (`review/r3-validation/gemini/07-analyst-psychology.png`) |
| Saved debate, forecast and evidence | Debate and verdict (`review/r3-validation/gemini/08-saved-debate.png`) · Forecast fan and baselines (`review/r3-validation/gemini/09-saved-forecast.png`) · Macro evidence (`review/r3-validation/gemini/10-saved-evidence.png`) |

## Assessment and ranked improvements

Gemini's handling of VIX and the analyst target on matching inputs shows that the Local mistakes were avoidable within the existing pipeline. Gemini's own RSI and volume claims also show that a different model alone leaves material reasoning risks. Provider path and news evidence affect what each model can address. The Local model's compression may matter, but these two runs cannot isolate compression, model capability, tool behavior or execution environment. The CPI and issuer-news issues are directly attributable to shared data handling, and model-reported confidence did not identify unreliable claims.

1. **Carry source semantics through to analysts and readers.** Mark the interpolated CPI denominator, attach explicit percentage-point units to yield changes and keep indicator values beside their deterministic labels. These inputs directly relate to errors in both reports.
2. **Make news relevance and grounding observable.** Highlight issuer articles and distinguish broader stories, native Search capability, Search actually used and sources actually returned. A successful probe led to a run with no shared brief or native sources. This difference also limits comparisons with Local.
3. **Make the quote interpretable while retaining the existing admission guard.** Itemize the base floor and conservative Search allowance in preview. Separate the budget admission estimate, measured tracked list-price cost and independently billed cost. A single trial can explain this quote's overestimate and is too small a sample to justify new thresholds.
4. **Use matched inputs for future quality comparisons.** Under a separate approved evaluation, pin an identical saved tool-evidence cutoff and compare the same horizon, invalidations and dated claims across more assets and runs. Preserve provider-specific differences and the evaluation exclusions. The successful Gemini run gives no evidence that an extra agent or critic is required.
5. **Persist operational evidence through the existing job and usage records.** Request timings and cache, search and repair counts would remove reliance on temporary instrumentation. Exact repeat evidence could be reviewed before changing tool behavior. This ranks below input semantics and cost clarity because both jobs completed and repeated reads in Gemini were chiefly cross-analyst.

Both authorized runs and their saved outputs are available for owner review. This validation made no pipeline, prompt, forecasting, evaluation or budget-safeguard changes.
