# Sextant presentation guide

The screenshots were captured in the application at a 1920 × 1080 viewport
with 2× rendering. Longer report and data views use full-page captures.
The presentation workspace shows **Offline demo** because capture used an
isolated database and recorded market data. The archived PAM report inside
that workspace is a genuine Gemini result supplied by the owner. It
predates this upgrade. The newer NVDA report and execution captures use
the offline fake provider.

## Presentation sequence

1. Open the dashboard, discovery and watchlist. Show that the same asset
   workspace is available before any analysis run.
2. Use the NVDA technicals view to show an indicator overlay. Use PAM to
   explain NYSE ADS listing versus Argentine energy exposure. Compare the
   PAM and AAPL financial statement tables and their original reporting units.
3. Show the gold real-yield view, the PAM news timeline and provider
   availability. Explain why publication, retrieval and vintage times differ.
4. Show research profile selection, analysis progress and tool events.
   Explain that shared observations and agent-requested tool results are
   recorded separately.
5. Review evidence citations in the fixture report. Then open the original
   PAM Gemini report, its analyst findings, debate, Judge verdict and
   Monte Carlo forecast. Close with usage, history and the single-run ZIP.
6. Use the architecture diagrams for the technical discussion.

## Workspace screenshots

| Asset | What it shows |
| --- | --- |
| [Dashboard](screenshots/overview/dashboard.png) | Main research entry points and recorded market context. |
| [Asset discovery](screenshots/overview/discovery.png) | Curated assets and discovery. |
| [Watchlist](screenshots/overview/watchlist.png) | A saved NVDA watch item. |
| [NVDA overview](screenshots/overview/nvda.png) | The canonical daily price and volume chart. |
| [BTC-USD overview](screenshots/overview/btc-usd.png) | Crypto market context and applicable sentiment where recorded. |
| [Gold futures overview](screenshots/overview/gold-futures.png) | Gold futures price and observed market data. |
| [NVDA Bollinger bands](screenshots/technicals/nvda-bollinger.png) | Completed candles, volume, optional overlays and deterministic indicators. |
| [PAM technicals](screenshots/technicals/pam-ads.png) | Recorded PAM market evidence and the selected EMA overlay. |
| [AAPL financials](screenshots/fundamentals/aapl-reported.png) | Annual income statement and history based on the original 10-K. |
| [PAM financials](screenshots/fundamentals/pam-reported.png) | Original-currency IFRS figures, history and 20-F reference. |
| [Gold macro](screenshots/macro/gold-real-yields.png) | Selectable macro history, real yields and numeric regime evidence. |
| [PAM event timeline](screenshots/news/pam-event-timeline.png) | Replayed multi-source headlines with issuer and market context. |
| [Provider inventory](screenshots/evidence/provider-inventory.png) | Data capabilities and the isolated workspace’s provider availability. |

The AAPL and PAM example statements use selected values from the original
filings in the presentation fixture transport. They are suitable for
showing normalized statement rendering and leave other fields unavailable.
[Apple 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm), [Pampa Energía 20-F](https://www.sec.gov/Archives/edgar/data/1469395/000129281426002185/pamform20f_2025.htm)

## Research and evidence screenshots

| Asset | What it shows |
| --- | --- |
| [Research configuration](screenshots/research/configuration.png) | Research profiles and the analysis launch controls. |
| [Analysis in progress](screenshots/research/analysis-in-progress.png) | Actual progress layout driven by an offline fake-provider job. |
| [Agent tool activity](screenshots/agents/tool-activity.png) | Source calls and execution events of the offline job. |
| [Citation coverage](screenshots/evidence/fixture-citations.png) | Agent-scoped resolution and links to the fixture evidence. |
| [Archived PAM report](screenshots/research/pam-archived-report.png) | Saved output of the original live Gemini committee. |
| [PAM analyst findings](screenshots/agents/pam-analyst-findings.png) | Original live analyst output. |
| [Debate and Judge verdict](screenshots/agents/pam-debate-and-judge.png) | Recorded Bull and Bear turns and Judge synthesis. |
| [Monte Carlo and baselines](screenshots/forecasts/pam-monte-carlo-and-baselines.png) | The forecast fan, probability and quantitative baselines of the archived PAM run. |
| [Archived PAM provenance](screenshots/evidence/pam-live-provenance.png) | Saved provider snapshots and gaps from the live run. |
| [PAM model usage](screenshots/research/pam-model-usage.png) | Recorded request counts, tokens, timing and tracked cost. |
| [Report export](screenshots/research/report-export.png) | The saved report’s ZIP download control. |
| [Research history](screenshots/research/history.png) | Archived and offline reports in the local ledger. |

## Architecture diagrams

| Diagram | SVG | PNG | What to explain |
| --- | --- | --- | --- |
| System architecture | [SVG](diagrams/01-system-architecture.svg) | [PNG](diagrams/01-system-architecture.png) | Browser, API, plugin engine, storage and evaluation. |
| Multi-source data | [SVG](diagrams/02-multi-source-data.svg) | [PNG](diagrams/02-multi-source-data.png) | One provider, normalization and evidence infrastructure serves both views. |
| Research pipeline | [SVG](diagrams/03-research-pipeline.svg) | [PNG](diagrams/03-research-pipeline.png) | Swing sequencing from admission through persistence. |
| Agent tool lifecycle | [SVG](diagrams/04-agent-tool-lifecycle.svg) | [PNG](diagrams/04-agent-tool-lifecycle.png) | Per-role grants, validated execution and cited evidence. |
| Committee and debate | [SVG](diagrams/05-committee-debate.svg) | [PNG](diagrams/05-committee-debate.png) | Specialized opinions, aggregation, debate and Judge adjustment. |
| AI and quantitative forecasts | [SVG](diagrams/06-ai-quant-forecast.svg) | [PNG](diagrams/06-ai-quant-forecast.png) | Separate canonical inputs, committee score and quantitative comparators. |
| Monte Carlo | [SVG](diagrams/07-monte-carlo.svg) | [PNG](diagrams/07-monte-carlo.png) | Seeded log returns, price paths, percentiles and reported uncertainty. |
| Evidence and point in time | [SVG](diagrams/08-evidence-and-point-in-time.svg) | [PNG](diagrams/08-evidence-and-point-in-time.png) | Completed bars, filing acceptance, macro vintage dates and citation resolution. |
| Profiles and ablation | [SVG](diagrams/09-profiles-and-ablation.svg) | [PNG](diagrams/09-profiles-and-ablation.png) | Profile comparisons with explicit experiment identity and fixed price basis. |

## Receipts and reports

- [Archived PAM live report ZIP](validation/pam-archived-live-export.zip). A portable export of the original owner-provided live research.
- [NVDA offline fixture ZIP](validation/nvda-offline-fixture.zip). A separate portable report with four shared preparation calls, ten enriched analyst tool calls and three resolved evidence IDs. Its News Researcher completed.
- [Live validation receipt](validation/live-validation.json). New HTTPS preflights failed before inference. New tracked cost was USD 0.00.
- [Backend tests](validation/backend-tests.txt), [frontend build](validation/frontend-build.txt), and [browser tests](validation/browser-tests.txt).
- [Capture manifest](validation/presentation-capture.json). Capture mode and asset-by-asset evidence classification.

## Demo and known limits

For a dependable demo, start the recorded workspace and choose NVDA from
Explore. Toggle an overlay, open PAM Fundamentals or News in the
presentation capture, then inspect the two sample reports. Use the saved
forecast fan to explain probabilistic ranges and baseline comparisons.
Avoid presenting archive provider coverage or the fixture evidence as a
fresh live result. Resolved IDs establish that evidence reached an agent.
The factual claim still needs review against its linked snapshot.

On a host with working provider access, the managed launcher can run
PAM or NVDA under a confirmed preview. Open the provider inventory first
and keep the USD 2 validation ledger separate. Start with a single
one-week run and reuse the saved report for later demonstrations. The
current executor could not establish external provider connectivity.
PAM-specific Argentina macro series, comprehensive ADR-adjusted
valuations, full filing-section extraction and new live Gemini results
remain unavailable here.

[Workspace setup and export](../guides/DATA_RESEARCH.md), [Provider status](../../DATA_PROVIDER_STATUS.md), [Implementation checkpoints](../../WORKSPACE_INTEGRITY_PROGRESS.md)
