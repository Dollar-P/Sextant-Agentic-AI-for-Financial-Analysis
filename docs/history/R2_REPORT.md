# R2 asset workspace review

Research opens at `/`. An analyst can search for an asset, inspect its price and volume history, and switch among technicals, fundamentals, macro and news with an empty research database. A separate panel opens saved research when available. R2 is implemented and verified on `codex/research-workspace` and awaits owner review.

## Acceptance evidence

| Task | Implementation and verification |
| --- | --- |
| R2-01 | Discovery searches the curated list by ticker or name. An exact ticker can also be opened directly. Yahoo Finance search is explicit in provider mode. The asset page retains ticker context across tabs and links to ticker-filtered History. Among the returned runs, the latest saved research panel prefers the most recent identifiable real report and falls back to the most recent available report. The report links back to its asset. Chrome verified NVIDIA discovery and both directions of saved report navigation. [Discovery](../../web/src/features/market/Explore.tsx), [Asset workspace](../../web/src/features/market/Asset.tsx), [Search route](../../api/routes/market.py). |
| R2-02 | The native SVG chart displays adjusted daily OHLC and aligned volume. The 1M, 3M, 6M and 1Y controls request different provider windows. Hover and the keyboard slider inspect exact bars. The API preserves the previous candle and provenance fields, adds range, resolution and source metadata, and returns explicit empty or unavailable states. Python checks covered invalid requests, interval fallback, range limits and nonfinite values. Chrome verified a changed candle count and keyboard inspection. [Chart](../../web/src/features/market/MarketChart.tsx), [History route](../../api/routes/market.py), [API tests](../../api/tests/test_market_data.py). |
| R2-03 | Category reads load independently. Technicals run the existing feature plugins with manifest defaults and show their latest bar observation. Fundamentals convert fractional ratios to percentages and carry provider currency where supplied. Macro distinguishes percentage points from rates and attributes each observation to FRED or Yahoo Finance. News shows original links, publishers and publication times. Tests covered indicator warmup, mixed macro sources, unsupported crypto fundamentals and unknown observation times. Chrome verified all five tabs and the recorded NVDA gross margin of 74.92%. [Category API](../../api/market_data.py), [Asset renderer](../../web/src/features/market/Asset.tsx). |
| R2-04 | The API checks the active transport before running remote search and reports when offline mode blocks it. Recorded transports bypass the provider cache, and new provider entries use a separate live key prefix. Tests exercised a fake remote search, unavailable search, cache isolation in both directions, byte-identical reads on an existing SQLite file, and GETs on a fresh install that left SQLite absent. [App startup](../../api/main.py), [Shared fetchers](../../core/data/__init__.py), [Read-only checks](../../api/tests/test_api.py). |
| R2-05 | The offline browser flow opens current data without a saved run. In the seeded copy it opens a saved report and its historical evidence from the asset workspace. Regressions cover failed and absent analysts, sparse imports, the BTC volatility fallback, saved forecasts and baselines, snapshots, replay, experiment comparisons and evaluation exclusions. All five narrow asset views fit the viewport. The asset flow made no POST requests. [Browser checks](../../web/e2e/smoke.mjs), [R1.1 fallback investigation](R1.1_REPORT.md). |

## Implementation decisions and limits

- The analyst data API is a small typed projection of shared fetchers. It exposes four allowlisted categories and reuses the technical feature computations independently of model tool payload trimming. The chart uses the existing browser stack. R2 required no schema migration. Model tool contracts, saved evidence, forecast methods and evaluation rules are preserved.
- The header identifies current market data and its transport. A saved report keeps its original evidence on its own route. Prices are adjusted bar closes and timestamps identify the observed bars. Upstream fetch and release times remain unavailable where the provider or cache has no timestamp. The response time in **Data timing and coverage** is an API timestamp.
- Search is discovery. Exchange, currency and provider coverage can remain unverified. Recorded coverage varies by ticker and interval. The company view has current key statistics with no historical statements. Macro shows general context and observation dates with unverified publication vintages. News keeps the provider’s set and ordering. Live provider coverage, quote delays and real-world publication times were outside offline verification.
- Chart ranges and technical lookback are independent. The chart requests daily bars, while the indicator view uses up to 400 available daily bars. Short history can leave some indicators unavailable. The browser cancels superseded requests. A provider call already in progress can continue on the server.
- At 390 px, the Overview emphasizes price and volume first, then saved research. Metric groups stack and require some vertical scrolling. The historical report link in the asset header remains in view at the top. Report launch remains a mock action in History.

## Verification

| Check | Result |
| --- | --- |
| Full Python regression with `MOCK_SPEED=0` | **547 passed, 36 warnings**. Warnings concern NumPy timedelta deprecations and optional PySocks support. |
| Vite production build | Passed with `npm.cmd run build` from `web/`. |
| Chrome smoke with `--screenshots review/r2` | **69/69 passed**, including 14 fresh and 55 seeded checks. Zero browser console errors and zero external browser requests. No paid models or live data sources were used. The expected BTC-USD missing-15-minute-data warning appeared during fixture seeding and the report displayed the fallback notice. |

The rendered Chrome review covered the desktop and 390 px layouts. The initial narrow chart used scaled axis labels that were difficult to read. The final chart sizes its view to the available width so the axes remain readable, and the captures show that version.

## Screenshots

| View | Desktop · 1440 × 1120 | Narrow · 390 × 900 |
| --- | --- | --- |
| Discovery | [Desktop](../../review/r2/desktop-00-discovery.png) | [Narrow](../../review/r2/narrow-00-discovery.png) |
| Overview | [Desktop](../../review/r2/desktop-01-overview.png) | [Narrow](../../review/r2/narrow-01-overview.png) |
| Technicals | [Desktop](../../review/r2/desktop-02-technicals.png) | [Narrow](../../review/r2/narrow-02-technicals.png) |
| Fundamentals | [Desktop](../../review/r2/desktop-03-fundamentals.png) | [Narrow](../../review/r2/narrow-03-fundamentals.png) |
| Macro | [Desktop](../../review/r2/desktop-04-macro.png) | [Narrow](../../review/r2/narrow-04-macro.png) |
| News | [Desktop](../../review/r2/desktop-05-news.png) | [Narrow](../../review/r2/narrow-05-news.png) |

## Manual review

Build the frontend and start a seeded, isolated fixture workspace from the repository root in PowerShell.

```powershell
Push-Location web
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe scripts\ui_smoke.py --serve
```

1. Open the loopback URL printed by the script. Type **NVIDIA**, open **NVDA**, and compare **1M** and **1Y**. Hover over the chart and use the **Inspect bar** slider with the arrow keys.
2. Open **Technicals**, **Fundamentals**, **Macro**, and **News**. Compare the indicators and units, open **Data timing and coverage**, and check the distinction between observation dates and unavailable times.
3. Return to Overview and choose **Open saved report**. Open **Data & Evidence** there to inspect historical snapshots. Use the report ticker to return to the asset, then use **Research history** to verify the NVDA filter.
4. Open `/asset/BTC-USD?view=fundamentals` for an unsupported category and `/asset/UNAVAILABLE` for missing prices. Use Chrome’s device toolbar to repeat the walkthrough at 390 px.

The automated smoke runs the same asset flow against a fresh database path before seeding, and verifies that GET requests leave that file absent.
