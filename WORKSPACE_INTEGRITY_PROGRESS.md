# Workspace and research integrity upgrade

## U0 — Audit

The workspace has no Git metadata. The original PAM archive was available at
`../sextant_report.zip` and the matching saved run was available in
`data/research_v2.db`. Read both without modifying the source records.

The archived PAM run used Gemini Flash Lite, Swing 1W, and `multi_source_full`.
It contains 17 evidence snapshots, 16 measured model requests, 53,616 input
tokens, 3,259 output tokens, and USD 0.0289873 tracked cost. Shared evidence
contained supplemental technical, macro and news items. Analyst traces contain
eight legacy calls and zero enriched calls. The output lists source names,
with zero resolved evidence IDs. The saved search mode is `grounded`, which
exits the separately scheduled News Researcher before invocation. Domain
failures were recorded under research data and absent from run degradation.

The current Asset Workspace reads the old market API categories. Enriched
tools use Router/Evidence and can be reused through a read-only projection.
The SEC adapter expects `us-gaap` and only domestic forms. PAM's original
20-F identifies it as an Argentine issuer using IFRS and describes its
25-to-one NYSE ADS. This explains why the older code has no supported IFRS
selection path. The archive does not preserve the original upstream SEC
response, so the exact exception remains unconfirmed. The Stooq and Cboe
archive codes likewise cannot identify upstream response bodies.

A new connectivity preflight failed to connect to Gemini, SEC, Alpaca, FRED,
Stooq and Cboe from this executor. Key presence was checked without printing
values. The archived user run is independent of the new validation.

## Execution

- U1 — Reuse normalized providers in the workspace and improve issuer, feed and failure handling.
- U2 — Add lazy, asset-aware workspace panels and chart controls using the refreshed interface.
- U3 — Scope evidence and tools, resolve citations, record news stage outcomes and reinforce horizon integrity.
- U4 — Expose execution metadata and portable per-run exports.
- U5 — Attempt managed live validation within the authorized cumulative budget.
- U6 — Run regressions, capture actual application states and generate source-based diagrams.

## Checkpoints

| Phase | Evidence |
| --- | --- |
| U1 | Read-only, on-demand workspace projection uses the same provider router, evidence schemas, normalized bars and feature plugins. EDGAR recognizes foreign issuer forms and IFRS concepts, preserving reporting currency, accession and filing acceptance timestamps. Stooq distinguishes an access response from unexpected CSV. Cboe redirects have a separate failure code. |
| U2 | Five workspace tabs display feed-aware candles, toggled indicators, statement tables and fiscal trends, selectable macro history, filtered headline clusters and source coverage. Yahoo remains the canonical forecast feed and a labeled supplemental data source. |
| U3 | Research profiles select versioned horizon-aware instructions, per-agent shared context, source-aware citations and an explicit News Researcher step for news-enabled swing runs. The older default grounded behavior remains visible as a skipped state. Provider gaps populate run degradation. |
| U4 | Tool catalog and execution events include bounded metadata. Report panels show per-agent citation availability and link resolved IDs. The single-run ZIP exporter serializes UTF-8 and redacts credential fields. |
| U5 | Authenticated Gemini model-list preflight and nine independent provider preflights failed to establish HTTPS connections. No billable request was submitted. The original archived PAM run remains the only genuine Gemini run reviewed. |
| U6 | Presentation captures use the actual application with an isolated database copy. The prior PAM report is archived live output. Other research executions use the scripted or fake model. Test receipts and an indexed presentation guide are under docs/presentation. |

## Verification and presentation

- The complete Python suite passed with 603 tests and 36 dependency warnings.
- The TypeScript and Vite production build passed.
- Chrome passed 142 checks across fresh, seeded, managed fixture and workspace modes. The test verified that indicator overlays make no additional workspace request.
- The capture manifest indexes 25 application screenshots at 2× rendering. The presentation includes nine diagrams in both SVG and PNG, plus two verified ZIP exports. All indexed artifact links exist.
- The newer offline NVDA report contains four shared preparation calls, ten enriched analyst tool calls, three resolved IDs, zero unresolved IDs and a completed News Researcher. These are offline results. The original PAM report retains its previous coverage and citation gaps.
- Corrected build-time text encoding found during screenshot review. A regression test passes accented issuer text through ingestion and the UTF-8 archive exporter.

## Open items

- Fresh full live PAM and NVDA committees and post-change provider entitlements require working HTTPS access. No new provider success or model inference is claimed.
- PAM's native historical Argentina macro series, broader sector benchmarks, comprehensive ADR-adjusted valuations, and automatic semantic claim verification remain unavailable.
- The supplied workspace has no Git metadata. The local checkpoints are documented here.
