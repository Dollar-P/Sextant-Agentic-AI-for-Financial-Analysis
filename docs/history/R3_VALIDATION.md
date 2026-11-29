# R3.V real-world validation

The local validation captures, SQLite backups and raw exports referenced below are historical filenames from the original review. They are excluded from the source archive.

**28 November 2026 · Steps 1–3 complete.** NVDA loaded across all five asset views using live provider data. One owner-approved Local Swing run completed and the saved report reopened after restart. All validation used the disposable database `data/r3-validation-live.db`. The saved forecasts, evidence quality findings and screenshots are available for owner review.

The linked live captures, raw evidence and validation databases are local owner-review artifacts. The release commit includes this account of the results. The subsequent CPI and news changes apply to future observations, with the historical evidence preserved. [R4 reliability work](R4_REPORT.md#targeted-reliability).

## Step 1 · Live NVDA market data

The successful Chrome pass ran from 12:32:57 to 12:33:03 UTC on the dedicated loopback server with `offline: false`, Gemini disabled, and a fresh `data/r3-validation-live.db`. The browser issued 32 GETs across navigation, assets and API reads, with zero page errors. Yahoo Finance and FRED requests came from the backend. The captures are 1440 × 1120 with the browser timezone set to UTC.

### Adjusted price, volume and indicators

| Range selected in Chrome | Daily bars | First session | Latest session |
| --- | ---: | --- | --- |
| 1M | 22 | 2026-10-28 | 2026-11-27 |
| 3M | 64 | 2026-08-28 | 2026-11-27 |
| 6M | 128 | 2026-05-28 | 2026-11-27 |
| 1Y | 251 | 2025-11-28 | 2026-11-27 |

- The four ranges returned ordered, unique daily bars and the same latest candle. Sextant displayed **open $151.90, high $151.98, low $145.39, close $150.49 and volume 185,759,600**. The previous close was **$149.30** and the change rounded to **+0.80%**. A separate Yahoo chart endpoint request matched every field at the displayed precision. Yahoo's quote summary showed a slightly different open of $151.94 and volume of 185,759,641. The close, previous close and high–low agreed. [Yahoo daily chart response](https://query1.finance.yahoo.com/v8/finance/chart/NVDA?range=2y&interval=1d), [Yahoo quote summary](https://finance.yahoo.com/quote/NVDA/).
- The app showed the last daily bar as **2026-11-27 05:00 UTC**. That is midnight in New York for the session date, while the direct raw chart carried **14:30 UTC** and Yahoo's quote summary reported the session close at **18:00 UTC**. The current timestamp identifies the daily bar and cannot establish trade, close or receipt time. API delivery was separately recorded at **2026-11-28 12:32:57 UTC** for the first range. Upstream availability and retrieval times were null. The app's history contract left exchange and currency null even though the direct chart response identified Nasdaq (`NMS`) and USD. [Yahoo historical prices](https://finance.yahoo.com/quote/NVDA/history/), [History API](../../api/routes/market.py).
- All seven technical fields populated. Independently averaging the adjusted closes from a separate two-year Yahoo chart download reproduced the 20-, 50- and 200-bar averages of **169.32, 202.28 and 202.43**. Sextant also showed **RSI 38.12**, **ATR 12.90**, **ATR/close 8.57%** and **volume z-score −0.91σ**. Dividing the API's unrounded ATR by the recorded last close reproduced the ATR percentage. The API attributed the indicators to Yahoo bars and feature plugin version `1.0.0`. [Yahoo daily chart response](https://query1.finance.yahoo.com/v8/finance/chart/NVDA?range=2y&interval=1d), [Indicator projection](../../api/market_data.py).

### Fundamentals

All 13 company and financial fields populated. Key values included market cap **$3.634 trillion** (displayed as **3.63T USD**), trailing P/E **16.04×**, forward P/E **9.06×**, price/book **13.60×**, gross margin **74.92%**, net margin **62.53%**, ROE **117.36%** and revenue growth **103.20%**. The US Yahoo quote summary agreed at its displayed precision on market cap, its quoted trailing P/E, net margin and ROE. Yahoo's valuation table showed different figures including **17.73×** trailing and **9.01×** forward P/E. The page's summary and valuation table can use different dates or inputs. Sextant returns no field-specific observation time or measurement period, so an exact reconciliation is unresolved. [Yahoo quote and financial highlights](https://finance.yahoo.com/quote/NVDA/), [Yahoo valuation table](https://finance.yahoo.com/quote/NVDA/key-statistics/).

NVIDIA's earnings release for the quarter ended October 25 reported **$115.8 billion** of revenue, **103%** year-on-year growth rounded as published, and **74.8% GAAP quarterly gross margin**. The growth corroborates the approximate result. The reported quarterly margin and Sextant's 74.92% vendor statistic can only be compared once both calculation periods and bases are known. [NVIDIA fiscal 2027 third-quarter results](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx).

### Macro sources and units

| Sextant value | Observation | Upstream cross-check |
| --- | --- | --- |
| Federal funds effective rate **3.88%** | October 2026 | Exact match to the FRED monthly average. This series is a monthly observation. [FEDFUNDS](https://fred.stlouisfed.org/series/FEDFUNDS/table). |
| 10-year Treasury **4.85%** and real yield **2.73%** | 2026-11-25 | Exact matches on their respective FRED series. [DGS10](https://fred.stlouisfed.org/series/DGS10), [DFII10](https://fred.stlouisfed.org/series/DFII10). |
| 10-year / 2-year spread **0.25 percentage points** | 2026-11-27 | Exact match to the difference published by FRED. [T10Y2Y](https://fred.stlouisfed.org/series/T10Y2Y). |
| Dollar Index **104.01** and VIX **23.81** | 2026-11-27 | Direct Yahoo chart responses matched the closes when rounded to two decimals. [Dollar Index](https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB?range=3mo&interval=1d), [VIX](https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX?range=3mo&interval=1d). |
| US CPI YoY **3.95%** | October 2026 | Reproduced the existing Sextant calculation. October 2025 is blank in FRED, so the code interpolates its index to **324.654** from September **324.245** and November **325.063**. October 2026 is **337.476**. The ratio gives **3.9494%**. The displayed figure therefore uses an estimated comparison month. The UI renders it without an interpolation flag. [FRED CPI observations](https://fred.stlouisfed.org/data/CPIAUCSL), [Existing CPI calculation](../../core/data/__init__.py). |

The Macro view returned all seven values with distinct FRED and Yahoo source links, observation dates and appropriate value units. FRED and Yahoo observations use their own calendars. The market view does not give release or retrieval timestamps.

### News relevance and failure behavior

- Yahoo returned **10** articles with publisher links and publication timestamps on November 28, from **11:12:02 to 12:10:02 UTC**. **Two** headlines explicitly named NVIDIA or NVDA. TIKR's export-exposure article and Stocktwits' leadership coverage were directly relevant. Nuclear, cannabis and XRP headlines appeared alongside them. Stocktwits independently showed **06:30 EST**, matching Sextant's **11:30 UTC**. TIKR's page corroborated the date, with minute-level attribution coming from Yahoo's feed. The current normalization retains provider order and does no issuer-relevance ranking. [TIKR article](https://www.tikr.com/blog/dan-ives-calls-nvidias-china-and-asia-exposure-a-containable-15-to-20-of-revenue-huang-faces-congress-next-week), [Stocktwits article](https://stocktwits.com/news-articles/markets/equity/jensen-huang-returns-to-nvidia-musk-says-the-mistake-has-been-corrected-and-trump-weighs-in-mag-7-voices-this-week/cNRRyycR9nP), [News normalization](../../core/data/__init__.py).
- A genuinely empty future date window on the live server returned HTTP 200 with `no_data` and “No usable bars in the requested window.” In the earlier network-restricted attempt, DNS resolution and the Yahoo cookie fetch timed out. Sextant initially displayed the price source as unavailable. Later, yfinance logged a failed request as “possibly delisted” and returned no bars, which Sextant mapped to `no_data`. The network-enabled repeat returned all four NVDA ranges successfully. The failure evidence shows a distinction the UI can make when a transport exception reaches the API and a case where a provider-library empty response loses that distinction. Unavailable capture (`review/r3-validation/network-restricted-unavailable.png`), Empty on network failure (`review/r3-validation/network-restricted-empty.png`), [Empty-series handling](../../core/data/__init__.py).
- Yahoo's public HTML pages sometimes returned an HTTP 429 in the separate browser-source check. The direct Yahoo chart responses and the successful app pass served the market data described above. These observations cover a single asset and one session, so sustained availability remains unverified.

### Live Chrome captures

| View | Screenshot |
| --- | --- |
| Adjusted candles and volume | 1M (`review/r3-validation/live/02-overview-1m.png`) · 3M (`review/r3-validation/live/01-overview-3m.png`) · 6M (`review/r3-validation/live/03-overview-6m.png`) · 1Y (`review/r3-validation/live/04-overview-1y.png`) |
| Technicals | Seven indicators (`review/r3-validation/live/05-technicals.png`) |
| Fundamentals | Company, valuation, profitability and growth (`review/r3-validation/live/06-fundamentals.png`) |
| Macro | FRED and Yahoo observations (`review/r3-validation/live/07-macro.png`) |
| News | Live results and publisher timestamps (`review/r3-validation/live/08-news.png`) |

## Step 2 · Local readiness and approval terms

The configured LM Studio OpenAI-compatible `GET /v1/models` returned HTTP 200 and advertised the exact ID **`prism-ml/bonsai-27b`**. Both role models resolve to `local:prism-ml/bonsai-27b` in Sextant, which sends the exact advertised ID. The model list verifies endpoint reachability and the ID. Structured output, tool calling, throughput and output quality require an inference test.

| Term | Preview returned at 2026-11-28 12:34:38 UTC |
| --- | --- |
| Asset and pipeline | **NVDA**, `swing_default` |
| Horizon and preset | **1W**, **Quick** |
| Provider and purpose | **Local / LM Studio**, `smoke` verification tag, excluded from headline evaluation |
| Scope | News research, five analysts (business, technical, valuation, macro and sentiment), three debate turns and one judge |
| Planned requests | **Approximately 57** including possible tool-selection, final and repair turns. The preview allocates 41 analyst-side and 16 debate/judge-side requests, with zero capability probes. This is planning scope. Real request counts may differ. |
| Configured provider charge | **$0.00**. The local profile has no per-run paid threshold. Local hardware time and inference latency remain unmeasured. |
| Confirmation | The five-minute preview was left unconfirmed. Chrome made only the preview POST. Any approved run will use a fresh preview and recheck these terms. |

The browser preview reports connectivity as unverified because preview does not contact the model server. The separate model-list check supplies reachability evidence without generation. At this checkpoint the database had zero analysis jobs, model usage records, saved runs and research snapshots. Actual Local confirmation dialog (`review/r3-validation/live/09-local-preview.png`).

## Step 3 · Approved Local inference

After approval, I generated a fresh preview and checked the provider, both role models, data mode, forecast horizon, preset, cost and verification tag against the approved terms. Chrome submitted one confirmation. Sextant allocated run `c972a57c80d145a8807a112e017ba2bd`. The run used the existing prompts, source tools, analysis pipeline, forecasters and evaluation rules. Gemini was disabled.

The accounting below uses LM Studio HTTP request and response metadata measured at the application boundary, the original SSE stream and SQLite. Temporary validation instrumentation recorded request phase, status, reported token usage and elapsed time. It left the request payload and execution behavior unchanged. Prompt bodies, credentials and raw inference transcripts were outside the capture.

### Execution and coverage

The job completed in **11m 9.7s** from 12:43:25.836 to 12:54:35.517 UTC. It made **27** inference requests against the planning scope of approximately 57. All 27 returned HTTP 200 and reported the exact approved model. SQLite recorded **79,480 input tokens**, **4,386 output tokens**, **zero reasoning tokens** and **$0.00** tracked charges. There were **17 tool-selection requests and 10 structured requests**, with **zero logged validation failures or repair attempts**, **zero failed or missing analysts** and **zero fatal or nonfatal stage errors**.

| Role | Requests | Input tokens | Output tokens | Model round-trip time | Analyst elapsed time | Score / reported confidence |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| News researcher | 4 | 6,924 | 530 | 68.3s | — | Shared brief saved |
| Business | 3 | 8,619 | 495 | 78.9s | 79.1s | +0.65 / 82% |
| Technical | 3 | 8,068 | 612 | 82.7s | 83.0s | −0.45 / 72% |
| Valuation | 4 | 14,736 | 672 | 106.1s | 106.4s | −0.35 / 72% |
| Macro | 5 | 17,100 | 538 | 99.5s | 99.6s | +0.35 / 72% |
| Market sentiment | 4 | 15,865 | 681 | 114.0s | 114.2s | −0.45 / 65% |
| Bull opening | 1 | 1,680 | 152 | 21.0s | — | Saved |
| Bear rebuttal | 1 | 1,802 | 197 | 25.9s | — | Saved |
| Bull reply | 1 | 1,872 | 168 | 23.6s | — | Saved |
| Judge | 1 | 2,814 | 341 | 43.4s | — | −0.15 adjustment / 42% |

Model round-trip time totaled **663.3s**, with a longest request of **61.0s**. Individual analyst elapsed time comes from analyst start and finish events. The broader analyst stage lasted **485.5s**, including feature preparation. The saved run's `elapsed_s` was **0.0**, and all 27 persisted usage-row latency fields were null. The job timestamps and request telemetry supply the actual duration. [Saved run writer](../../core/record.py), [Pipeline timing](../../core/pipeline.py).

### Tool work and repetition

- The model proposed **27 tool calls**, of which **20 executed successfully**. The executed calls were seven news, four price history, two web search, two fundamentals, two indicators, two sentiment and one macro. The **24 saved snapshots** include stage and feature inputs in addition to the agent requests. The instrumentation measured model requests and source-tool invocations. Upstream requests behind the shared data cache were outside the count.
- The Local backend stopped four repeated tool-selection sequences for Business, Technical, Valuation and Market Sentiment. The suppressed proposals had already consumed model round trips. An exact duplicate stock-sentiment request still executed twice in Market Sentiment because one turn also asked for a new price-history window. Macro repeated the same news topic with progressively smaller limits. Multiple analysts independently requested identical fundamentals, indicators and price windows. Cross-analyst corroboration can be useful, but the repeated news subsets and duplicate sentiment provide little incremental evidence. [Local tool loop](../../core/llm/providers/openai_compat.py).

### Evidence and numerical consistency

- Business correctly drew its revenue growth **103.2%** and gross margin **74.92%** from the fundamentals snapshot. It described **61.09%** as the price's fraction of the mean analyst target. The cited inputs, **$150.49** and **$242.43**, give a price/target ratio of **62.08%**. The **61.09%** value is the target's premium over the price. Valuation stated that relationship correctly. The Business report's number check did not flag the reversed relationship. A vendor long-horizon target also supplies weak evidence on its own for a one-week view. [Target feature](../../plugins/features/pct_to_target/algo.py).
- The Technical report's RSI **38.1** and SMA20 **169.32** match the saved indicators. The proposed invalidation says closing above SMA20 would invalidate the named death-cross regime. The classifier compares SMA50 against SMA200. A close above SMA20 can weaken the short-term bearish thesis, while the regime can remain unchanged. [Signal classifier](../../plugins/features/signal_labels/algo.py).
- The Macro report copied **3.95% CPI YoY** from snapshot 16 and called inflation stable. That snapshot retains the value and date without the interpolated October 2025 denominator or a comparable trend series. The report also construed **+38.43%** one-month VIX change as a contraction. The source shows an increase. It described the ten-year yield change of **−0.15 percentage points** as **−0.15%**. Neither error triggered a report flag. Its invalidation refers to a close below SMA50 even though the input close was already below it.
- The issuer news tool returned six stories, including NVDA coverage and several unrelated stocks. The generated shared brief omitted the unrelated cannabis and nuclear-stock headlines from that list, then added two gold stories from a broader inflation search. One source snippet said inflation was **3.8% in the year to October** on the Federal Reserve's preferred measure. The brief changed that to **3.8% year-to-date**. This is a reporting mistake about the measurement period and independent of the interpolation behind the **3.95%** CPI YoY reading. The original source snippets and brief are retained.

### Debate, verdict and forecast

- All three debate turns were saved. The bull gave weight to revenue growth, gross margins and the analyst target. Both bull turns repeated the price/target and VIX-direction errors. The bear emphasized the bearish technical indicators and near-term political risk. The judge noted elevated VIX as a risk and took a mildly bearish view, while the summary still characterized macro conditions as supportive.
- The aggregate score was **+0.0013**. The judge applied **−0.15** for a final score of **−0.1487** with **42% model-reported confidence**. The thesis favored near-term technical weakness and political risk despite strong fundamentals. The judge listed a December 4 congressional hearing. The retained brief supported only “next week,” while the publisher reviewed in Step 1 reported December 1 and December 3 appearances. December 4 remains unverified. [Publisher coverage](https://stocktwits.com/news-articles/markets/equity/jensen-huang-returns-to-nvidia-musk-says-the-mistake-has-been-corrected-and-trump-weighs-in-mag-7-voices-this-week/cNRRyycR9nP).

The forecast used a **$150.49** input and **3.17% daily volatility** from the one-year history of 251 daily bars. Five daily steps were simulated with seed `1031370298`. The stored target was **2026-12-05 12:43:25 UTC**, one calendar week after the run. This Saturday target is a calendar timestamp for a forecast expressed in five daily steps. No outcome has been evaluated. [Forecast stage](../../core/stages/__init__.py).

| Saved forecast | P10 | P50 | P90 | Estimated P(up) | Median change vs input |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary Monte Carlo | $136.76 | $149.66 | $164.07 | 46.79% | −0.55% |
| Random walk | $137.42 | $150.49 | $164.81 | 50.00% | 0.00% |
| Momentum | $135.00 | $147.85 | $161.91 | 40.13% | −1.76% |
| SMA trend | $135.00 | $147.85 | $161.91 | 40.13% | −1.76% |
| Quant only | $133.33 | $146.02 | $159.92 | 33.54% | −2.97% |

Momentum and SMA trend gave the same distribution in this run because they selected the same direction and use the same tilt and volatility. The primary median was close to the input price compared with its P10–P90 spread. This run verifies the workflow and the forecast rendering. The evidence and interpretation errors limit what the model's conclusion can support. [Momentum baseline](../../plugins/forecasters/momentum/algo.py), [SMA baseline](../../plugins/forecasters/sma_trend/algo.py).

### Preserved report and restart verification

I stopped the original worker server and restarted the standard managed launcher on the same disposable database. The old SSE stream was absent, the job still read **Completed**, and the saved report reopened from the job and remained discoverable in the NVDA job list and History. The stored job, report and all 24 evidence objects matched before and after restart, with canonical SHA-256 `2a58909e2d47c3e604526949dfad1481cb46083a8f6b70862727cf2c6082cf5c`. SQLite kept one job and one research run with the `smoke` exclusion and zero evaluations for the five forecasts.

The portable JSON archive contains the full saved report, all snapshot payloads and provenance, execution metrics and per-request metadata. A separate SQLite backup passed `PRAGMA quick_check`. To review it in Sextant, set `SEXTANT_DB` to that backup, start the standard API in offline mode, and open `/run/c972a57c80d145a8807a112e017ba2bd` on its loopback URL. Complete report and evidence JSON (`review/r3-validation/genuine/nvda-local-smoke-evidence.json`), Local SQLite backup (`data/r3-validation-nvda-c972a57c.db`).

| Genuine Chrome view | Screenshot |
| --- | --- |
| Active execution | Admitted job (`review/r3-validation/genuine/10-job-admitted.png`) · Live analyst reasoning (`review/r3-validation/genuine/11-live-analyst.png`) · Live debate stage (`review/r3-validation/genuine/12-live-debate.png`) · Completed job before restart (`review/r3-validation/genuine/13-terminal-job.png`) |
| Reopened after restart | Durable job (`review/r3-validation/genuine/14-reopened-job.png`) · Saved Overview (`review/r3-validation/genuine/15-saved-overview.png`) · 390 px Overview (`review/r3-validation/genuine/20-narrow-saved-overview.png`) |
| Saved analyst reports | Business (`review/r3-validation/genuine/16-analyst-business.png`) · Technical (`review/r3-validation/genuine/16-analyst-technical.png`) · Valuation (`review/r3-validation/genuine/16-analyst-valuation.png`) · Macro (`review/r3-validation/genuine/16-analyst-macro.png`) · Market sentiment (`review/r3-validation/genuine/16-analyst-psychology.png`) |
| Debate, forecast and data | Debate and verdict (`review/r3-validation/genuine/17-saved-debate.png`) · Forecast fan and baselines (`review/r3-validation/genuine/18-saved-forecast.png`) · Saved macro evidence (`review/r3-validation/genuine/19-saved-evidence.png`) |

The reopened views rendered in Chrome using GET requests only, with zero page errors and no page-width overflow in the narrow Overview.

## Step 4 — Gemini comparison

One approved Gemini NVDA smoke run completed on a disposable copy of the Local validation database. Both original reports and their evidence are preserved. The comparison covers financial reasoning, execution and the difference between the preview and tracked provider cost. [Model comparison and genuine Gemini captures](MODEL_COMPARISON.md).

## Recommended improvements

1. **Surface interpolated CPI.** Carry the missing comparison month and approximation method into the analyst view and model-facing evidence, or report the year-over-year value as unavailable when the official comparison month is absent. Until then, check any use of that figure during the Local quality review.
2. **Separate daily bar dates from market times.** Show a session date for day-level data. Retain provider currency, exchange and timezone where verified, and show a close or last-trade timestamp only when the source supplies it.
3. **Distinguish provider failure from empty data.** Preserve transport errors when yfinance can surface them and add a retry affordance. Include the existing DNS-to-empty behavior in regression coverage.
4. **Provide periods for fundamentals.** Carry provider field definition and fiscal period or as-of date when available. The differing Yahoo valuation surfaces show why a numeric match alone is insufficient.
5. **Improve news relevance.** Use provider ticker tags where present to promote issuer coverage and label broader stories as market context. Retain original links and publication times.
6. **Check the relationship expressed by the model.** The numeric check can match a value while the prose reverses its sign or changes its denominator, unit or measurement period. Add explicit comparisons and same-horizon checks for high-impact claims before relying on a consensus score.
7. **Capture timing and reduce redundant turns.** Persist request and run timings through normal execution. Investigate reusing already returned evidence for exact or subset requests, and verify whether those repeat turns can be avoided without losing provenance.
