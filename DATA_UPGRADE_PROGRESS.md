# Multi-source data upgrade

## D0 — Architecture audit and execution plan

The provided workspace is a source snapshot with no Git metadata. The separate
checkout at `D:/sextant/sextant` is on another branch, has local modifications
and is outside the writable workspace. Phase checkpoints are recorded here.

| Area | Existing implementation and extension point |
| --- | --- |
| Data and fixtures | `core/data` wraps Yahoo Finance and HTTP behind a swappable transport, using TTL-backed SQLite caching for live responses. Recorded transports must never access the live cache or network. |
| Tools and registry | Source plugins declare schemas, asset grants, TTL, payload size and point-in-time properties. `SourceExecutor` validates inputs, records bytes and latency, and saves snapshots. |
| Pipeline and forecasts | Swing and scalp use an explicit price and volatility stage, an agent committee and configured baselines. Historical analysis uses daily data and a restricted executor. The legacy Yahoo price basis is adjusted and does not establish a historical vintage. |
| Agents and features | Agents have per-asset grants, immutable prompt versions, and feature injections. Derived numbers belong in deterministic code. The planned evidence stage will share compact, cited observations before news and analyst execution. |
| Persistence and experiments | The run store retains snapshots, tool calls and versioned experiments. Provider metadata can extend the existing JSON records without a schema migration. |
| API and frontend | FastAPI serves read-only market and configuration projections alongside managed analysis. Provider inventory belongs in the existing Plugins view. Saved snapshots already have an evidence inspector. |
| Evaluation | Eligibility, baselines and metrics are governed by plan v2.1. Use data profiles for controlled exploratory comparisons while keeping the forecast price basis fixed. |

1. D1 adds normalized evidence, a provider registry, credential-safe transport and cache/fallback policy.
2. D2 adds market feeds and deterministic features with explicit feed labels.
3. D3 adds SEC filing and fact selection with filing acceptance cutoffs.
4. D4 adds a macro catalog, as-known ALFRED data and BLS.
5. D5 adds normalized, deduplicated news and SEC event intelligence.
6. D6 wires profiles, evidence, prompts, capability grants and the provider inventory.
7. D7 runs offline contracts and integration tests, records live validation and documents research limitations.

QuantLeak's home, datasets, Bloomberg, insider and open-HF directories were
consulted for discovery. Provider contracts are checked against provider docs.
Initial direct HTTPS probes for SEC, BLS and Cboe failed with connection errors.
The local environment file contains the listed credential fields. Checks
record only whether a field is present.

## Implementation checkpoints

| Phase | Delivered and verified |
| --- | --- |
| D1 | Typed provider policies, explicit feed selection, cache isolation, request deduplication, retry/cooldown and credential-safe request transport. Targeted tests cover missing credentials, timeouts, cache reuse and rate limits. |
| D2 | Yahoo, explicit Alpaca IEX raw daily bars, Stooq daily, Coinbase via optional CCXT and Cboe VIX. Fixture tests cover units, feed labels and completed candles. The forecast and outcomes retain the legacy Yahoo anchor. |
| D3 | SEC ticker resolution, submissions, income, balance and cash-flow facts, accession-aware ratios, filing and ownership tools, and limited peers and valuation. Fact selection tests check filing acceptance cutoff, periods, and currencies. Apple and NVIDIA statement amounts were independently checked against the original 10-Ks. |
| D4 | Catalog, FRED, conservative ALFRED vintages and mapped BLS series. Fixture verification covers data basis, vintage dates and exclusion of future observations. |
| D5 | Alpaca, Yahoo, GDELT, SEC 8-Ks and Federal Reserve releases through the event timeline. Tests check tracking-link removal, duplicate grouping and first-seen versus publication time. |
| D6 | Profile-scoped grants, shared evidence and immutable v3 prompt templates, provider inventory, per-domain coverage and evidence inspection. The fixture pipeline verified evidence IDs and specific tool grants at the actual model-call boundary. |
| D7 | Six research profiles, pinned experiment metadata, descriptive data use telemetry, provider and setup documentation, and an opt-in live check script. Application live checks returned zero usable rows across 18 attempts. Production build passed. Final regression status is recorded below. |

## Regression results

- Full Python suite passed with 597 tests. The 36 warnings came from the existing calendar, NumPy timedelta and optional SOCKS dependencies.
- The TypeScript and Vite production build passed.
- Chrome passed all 140 checks across fresh, seeded, managed fake-provider, and workspace modes. The new checks covered the provider inventory, full-profile launch and saved evidence links.
- NVDA completed an offline full-profile CLI run with five analyst reports and all four swing baselines. BTC-USD and GC=F also completed with five reports and no SEC evidence.
- The explicit NVDA legacy and full profiles used identical model IDs, prompt IDs, seed, price and volatility. Their experiment IDs differed.

## Outstanding work

- Re-run the provider validation script on a host with working DNS and HTTPS
  access. The current workspace cannot verify live entitlements or data
  delivery to a model. The CCXT package was unavailable to pip here.
- Use an actual Git checkout of `codex/research-workspace` to create checkpoint
  commits. The supplied directory has no `.git` metadata.
- Extend coverage for full filing sections, sector benchmarks, derivatives,
  investor relations and optional data providers as described in
  [provider status](DATA_PROVIDER_STATUS.md) and the [research guide](docs/guides/DATA_RESEARCH.md).
- Run controlled out-of-sample comparisons and human citation review before
  drawing any performance conclusions.

