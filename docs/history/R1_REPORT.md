# R1 Research Report Reader review

R1 implements the approved reader on `codex/research-workspace`. Saved analyses open as research reports using the existing run response and SQLite data. R1 made no schema, forecasting, prompt, plugin, or statistical evaluation changes. The fixtures shown below are scripted review examples, including synthetic narrative and missing-data cases. No live market source or LLM call was made during verification.

## Completed tasks

| Task | Implementation and evidence |
| --- | --- |
| **R1-01** Fresh-database reads | `core/store.py` distinguishes a genuinely missing file on a SQLite read-only open. `core/cost.py`, `evaluation/evaluator.py`, `evaluation/report.py`, and `api/queries.py` handle that condition at their read boundaries. Evaluation retains its plan, budget retains its configured limits, and models retain their normal estimate fallback. Existing empty or corrupt files still surface a storage error. API tests check read-only behavior and byte identity. |
| **R1-02** Saved and live contracts | `web/src/lib/report.ts` adapts the existing detail response, with nullable historical fields, provider evidence, ordered analysts and expected coverage based on the saved run configuration. `api/queries.py` uses the stored feature version when deciding whether current manifest metadata matches. Diagnostics retain raw detail. |
| **R1-03** Report reading | `web/src/pages/Run.tsx` and `AnalystReports.tsx` surface the verdict, thesis, risks, catalysts, invalidation, directional disagreement, all available analyst summaries, scenarios and levels, ordered debate and news. Internal prompts, traces, costs and raw data are accessible through disclosure controls. `web/src/styles.css` supplies the report hierarchy, section navigation and responsive layout. |
| **R1-04** Forecast and evidence | `ReportForecast.tsx`, `components.tsx`, `Snapshot.tsx` and `lib/format.ts` distinguish model confidence from forecast estimates, show the saved fan by model step and preserve baseline and outcome tables with provenance. Supplemental adjusted history is opt-in and separate. Missing snapshots and imported outcomes show their limited attribution. Source links accept HTTP(S) URLs. |
| **R1-05** Ticker history and stream recovery | `main.tsx` and `Runs.tsx` support `/runs?ticker=…` and keep `/` usable. `api/queries.py` uses the asset normalizer for filters. `lib/api.ts` scopes async results to the requested URL. `lib/useRunStream.ts` ignores native EventSource errors in its payload handler. `Run.tsx` checks saved detail after terminal or lost streams, with bounded retries. Replay retains its own identity and links to the original. |
| **R1-06** Offline verification | `scripts/ui_smoke.py`, `scripts/seed_ui_smoke.py`, and `web/e2e/smoke.mjs` exercise a nonexistent DB, then seed native swing and scalp, a deliberately partial run, and a sparse synthetic Funny Oracle record through the importer. The process copies resources to an isolated directory. `api/tests/test_api.py` covers absence, corruption, normalized ticker scope, unavailable snapshots and versioned feature descriptions. |

`AGENTS.md` now authorizes R1 and documents the self-seeding smoke command. `PROGRESS.md` records the review checkpoint.

## Verification results

| Check | Result |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -q` with `MOCK_SPEED=0` | **535 passed**, 36 warnings, 145.05 s on Python 3.13.11. The default test configuration excludes `live`. Warnings covered NumPy timedelta deprecations in calendar/statistics paths and an optional PySocks dependency. |
| `npm run build` in `web/` | Passed TypeScript and Vite production build. |
| `.venv\Scripts\python.exe scripts/ui_smoke.py --screenshots review/r1` | **34/34 checks** across fresh (5) and seeded (29) Chrome scenarios, with zero console errors and zero external browser requests. The scalp fixture lacked the 15-minute/60-day volatility series and used the existing fallback. Prompt activation wrote v5 only in the sandbox. |

Chrome initially reproduced a reconnect error caused by native EventSource errors sharing the pipeline `error` event name. The final browser run resumed from sequence `1` after a deliberate interruption and opened the saved result after a deliberately stale finalisation response. The API suite also exercised `Last-Event-ID` resume.

## Chrome review and screenshots

I inspected the actual Chrome renders at desktop and at 390 px. The review caught a default adjustment displayed on an imported report without a verdict, ambiguous evidence timestamps, and narrow chart labels that were too small. The reader now omits that default adjustment, identifies timestamps as recorded, and uses larger narrow chart labels. Tables with many columns scroll within their own region.

| View | Capture |
| --- | --- |
| Swing report and investment thesis | [01-swing-report.png](../../review/r1/01-swing-report.png) |
| Analyst reasoning, scenarios, levels and sources | [02-technical-analyst.png](../../review/r1/02-technical-analyst.png) |
| Debate, opposing points and news | [03-debate-and-news.png](../../review/r1/03-debate-and-news.png) |
| Forecast and baselines | [04-forecast.png](../../review/r1/04-forecast.png) |
| Saved evidence | [05-saved-evidence.png](../../review/r1/05-saved-evidence.png) |
| NVDA-filtered research history | [06-ticker-history.png](../../review/r1/06-ticker-history.png) |
| Fresh History and Evaluation | [07-fresh-history.png](../../review/r1/07-fresh-history.png), [08-fresh-evaluation.png](../../review/r1/08-fresh-evaluation.png) |
| Sparse legacy report and partial analyst coverage | [09-legacy-report.png](../../review/r1/09-legacy-report.png), [10-partial-analysts.png](../../review/r1/10-partial-analysts.png) |
| Narrow report and forecast | [11-narrow-report.png](../../review/r1/11-narrow-report.png), [12-narrow-forecast.png](../../review/r1/12-narrow-forecast.png) |

## Manual review

Build in `web/` from an installed checkout (`npm ci`, then `npm run build`). From the repo root, start the isolated fixture workspace.

```powershell
.venv\Scripts\python.exe scripts/ui_smoke.py --serve
```

Open the printed loopback URL in Chrome. Visit `/run/r1-swing` and read the conclusion before opening Technical, Debate & news, Forecast, and Evidence from the section links. Open one saved snapshot and follow its run backlink. Select **Load market history** to see the supplemental fixture series. Use **NVDA history** to confirm the ticker scope. Open `/run/r1-partial`, `/run/r1-scalp`, and `/run/legacy-r1-review` to inspect incomplete coverage, the no-debate path, and the imported outcome. Use Diagnostics to replay a report. Resize to approximately 390 px and scroll the forecast table inside its frame. Press Ctrl+C to stop the fixture server.

To reproduce the unseeded and seeded checks and regenerate the captures, run the command below. The fresh case runs before the seed step and checks that no database file was created by the reads.

```powershell
.venv\Scripts\python.exe scripts/ui_smoke.py --screenshots review/r1
```

## Acceptance and limitations

| Acceptance criterion | Evidence |
| --- | --- |
| A fresh offline install shows usable empty History and Evaluation views. Budget and model estimates can load with no DB creation. | Chrome fresh checks, API fresh and incompatible-store cases, and the harness file-existence assertion. |
| A user can read a saved thesis, analyst reasoning, an opposing argument, uncertainty and one snapshot without raw JSON. | Swing, analyst, debate, forecast and evidence captures. Chrome checks the keyboard analyst jump and both the analyst-to-snapshot and P50-to-snapshot paths. |
| Sparse and partial reports remain readable. | Legacy and partial captures, plus checks for missing verdict, missing price snapshot, retained outcome, failed and absent analysts, and scalp debate applicability. |
| Users can reach ticker history and still start a mock run or replay a saved one. | Filtered history capture, normalized API ticker test, and browser checks for stream reconnect, stale final detail, mock persistence and replay linkage. |
| Saved analysis remains distinct from supplemental data. | Browser request count is zero for saved report opening and one after pressing the load button. Forecast rendering uses saved steps and snapshots. |

- The reader cannot reconstruct original full bar series, claim-level citations, unspecified provider metadata, or an exact evaluation bar from old records. It shows stored metadata and explicit gaps. Some tool snapshots use the fetch time as their data timestamp.
- Five complete analyst reports create a long page. The section index and analyst jump links reduce navigation cost. Wide evidence and comparison tables still use horizontal scrolling on small screens.
- Live/replay event buffers are process-local. The reader retries against persisted detail, but a failed unsaved run or an expired replay has no durable recovery record in R1.
- The approved step-axis chart is used for the saved forecast. Baselines with saved horizon values appear as endpoint markers and in the comparison table. Supplemental history appears in its own chart. No calendar or path was fabricated for imported or endpoint-only records.
- No scope change from the approved plan. The synthetic review dataset embellishes only the isolated fixture DB to exercise saved verdict fields. Existing fixtures, user records and model output behavior are unchanged.
