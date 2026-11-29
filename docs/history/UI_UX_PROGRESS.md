# Sextant V2 progress

## Audit and baseline

- Created `codex/ui-ux-v2` from the clean research workspace checkpoint.
- Reviewed the existing product guides, frontend routes, research and launch flows, API contracts and Chrome coverage.
- Built the original production frontend and captured both system appearances. The offline browser suite passed 96 checks in each appearance. See [the implementation plan](../plans/UI_UX_PLAN.md).

## Shell, appearance and workspace pages

- Added the responsive sidebar, global asset search, page context and persistent appearance and interface preferences.
- Added Home, Explore, AI Analysis, Watchlist, Reports and Settings. Home prices come from the existing market history API and show the source, date and data mode.
- Added browser-local watchlist and recent assets, and used the existing server report filters for search.

## Guided analysis, reports and research tools

- Added a review step for the scripted demo and clear labels in Standard mode. The managed flow still uses server-generated previews, explicit consent and the existing cost guard.
- Added a timeline of reported stages and retained saved outcomes, analyst output, cancellation and interruption details.
- Added a plain-language report summary with the saved forecast distribution, source links, analyst findings and saved debate arguments. Research mode keeps the detailed sections directly available.
- Refined Research Lab, Plugins and Evaluation and added a keyboard-accessible evaluation glossary. History retains stable newest-first pagination.

## Changed files

| Area | Files and changes |
| --- | --- |
| Shell and preferences | `web/index.html`, `web/src/main.tsx`, `web/src/lib/workspace.tsx`, `web/src/ui/` and shared styles supply first-paint appearance, responsive navigation, global search, status feedback and persistent preferences. |
| Product destinations | `web/src/pages/Workspace.tsx`, `product.css`, `Asset.tsx` and `MarketChart.tsx` add Home, Explore, demo entry, Watchlist, Reports, Settings and shape cues for chart direction. |
| Research workflows | `AnalysisLaunch.tsx`, `AnalysisLive.tsx`, `Run.tsx`, `ReportOverview.tsx`, `AnalystReports.tsx`, `Runs.tsx`, `Evaluation.tsx` and `Tools.tsx` cover launch, progress, summaries, evidence, history and metrics. |
| Verification and launch | `scripts/ui_smoke.py` and `web/e2e/` add V2 coverage and a stable optional loopback port for the demo. |
| Guides and captures | `README.md`, `RESEARCH_GUIDE.md`, `ARCHITECTURE.md`, `PROGRESS.md`, `UI_UX_PLAN.md` and `review/v2/`. |

The frontend continues to use React, React Router, TypeScript and Vite. The browser already provides dialogs, disclosures, storage and appearance events. The existing SVG chart patterns and Playwright harness cover visualization and testing, so the redesign adds no dependencies. All UI reads and writes use the existing API contracts.

## Known limitations and deferred work

- Appearance, navigation state, watchlists and recently viewed assets are stored per browser and origin. Use a stable port to retain them across demo sessions.
- Report search matches tickers. History uses the server's newest-first cursor order. Full-text report search and arbitrary cross-page sorting would require a new query contract.
- Provider credentials and model IDs are configured locally. The app shows configured availability and market-data mode. Per-source connectivity probes and independent provider billing imports remain outside the UI.
- The Lab exposes saved analysis, experiment comparison and descriptive ablations. Deterministic feature backtests still run through Python. Plugin and pipeline editing remain file-based, and the prompt editor manages supported versioned prompt changes. [Research Guide](../guides/RESEARCH_GUIDE.md), [Plugin Guide](../guides/PLUGIN_GUIDE.md).

## Owner review

The review build uses fixtures and fake providers for verification. Start the offline demo from the repository root in PowerShell.

```powershell
Push-Location web
npm.cmd ci
npm.cmd run build
Pop-Location
.venv\Scripts\python.exe scripts\ui_smoke.py --serve --port 8000
```

Open the printed loopback URL. The README covers installation and the separately configured real-analysis launcher. [Startup options](../../README.md#choose-how-to-start-sextant).

## Workspace refresh

- Home launches a ticker-specific analysis directly and shows market provenance on each quote.
- The analysis page embeds configuration and review. Asset pages retain the dialog entry point. Both use the same form and existing server confirmation.
- The source archive ships the recorded test fixtures and the approved baseline review captures. Keep the original owner uploads for private databases and historical V2 screenshot exports.
