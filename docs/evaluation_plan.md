# Evaluation plan — version 1

> **Superseded on 2026-11-28 by [version 2](evaluation_plan_v2.md)** (before any result existed). Kept unchanged below for the record.

**Fixed on 2026-11-28, before any Sextant result exists.** This plan decides how forecasts are judged. It may not be
edited after results are seen. Any change creates `docs/evaluation_plan_v2.md` (with the date and the reason), and
reports state which plan version they use. Implemented by `evaluation/evaluator.py` and `evaluation/report.py`;
parameters live in `config/settings.yaml` and enter the experiment hash.

Research and education only. Not financial advice.

## 1. What is evaluated

| Item | Value |
|---|---|
| Assets | stocks: NVDA, AAPL, MSFT · crypto: BTC-USD, ETH-USD · gold: GC=F (other tickers are evaluated the same way, in their own cells) |
| Modes and horizons | swing: 1W, 1M, 3M (daily bars) · scalp: 15m, 1h, 4h |
| Primary forecaster | `monte_carlo_gbm` driven by the pipeline's team score (S_final) |
| Baselines (same run, same price, σ and horizon) | `random_walk` (no tilt; the main comparison) · `momentum` · `sma_trend` (swing) · `quant_only` (swing) · coin flip (direction only, P(up) = 0.5) |
| Outcome | the close of the bar at the target time (`evaluation/evaluator.py::actual_price`, ported from Funny Oracle) |

A **cell** is one experiment × mode × horizon × asset type. Results never mix experiments.

## 2. Metrics

| Metric | Use |
|---|---|
| **Brier score** of P(up) (coin flip = 0.25) | **primary metric**: decides "beats baseline" |
| Hit rate of the direction (P(up) > 0.5; exactly 0.5 = no call), Wilson 95 % CI | secondary |
| Log loss of P(up) | secondary |
| Pinball loss of P10 / P50 / P90, in return units | secondary |
| P10–P90 band coverage (target 80 %) | secondary (calibration of the band) |
| MAPE of P50 | secondary |
| Reliability diagram (10 bins) | secondary |
| Per-agent direction accuracy, per-model results, ablation (no debate, leave-one-agent-out, from stored reports) | descriptive only |

## 3. "Beats baseline"

In a cell, the primary forecaster **beats** a baseline only if all of these hold:
1. The sample is **≥ 30 evaluated, non-overlapping forecasts**. Overlapping horizons on the same ticker are thinned greedily (`core.stats.non_overlapping`). Each forecast is paired with the baseline forecast from the same run.
2. The mean paired difference Brier(primary) − Brier(baseline) is **< 0**.
3. The 95 % **paired circular block bootstrap** CI of that difference lies **entirely below 0** (`core.stats.bootstrap_diff`, block ⌈n^⅓⌉, 1,000 resamples, seed 0).

Otherwise the verdict is **does not beat** (n ≥ 30), or **no verdict** (n < 30).

- **Multiple comparisons:** each report states how many comparisons it makes and the Bonferroni threshold α/k (`core.stats.multiple_comparisons_note`). A result that is only significant at α = 0.05 is marked "not significant after Bonferroni".
- A pooled verdict per experiment and mode (all its cells together) is computed the same way, with the same n ≥ 30 rule.

## 4. Sample size

- **Fewer than 30 evaluated forecasts in a cell is a small sample.** Such cells are labelled "small sample — insufficient data", show their numbers with CIs, and give no verdict.
- Calibration (isotonic, or Platt when isotonic is degenerate) is fitted walk-forward only once a bucket has n ≥ 50. It is reported separately and never changes the raw-forecast verdict.

## 5. What never counts

- Runs tagged `mock` (no real model) or `legacy` (imported Funny Oracle predictions). They are kept and shown on demand, never in headline statistics (`core.store.headline_filter`).
- **LLM backtests on dates on or before the model's knowledge cutoff are contaminated.** The model may have seen the outcome, so they are labelled "contaminated — not evidence" and never count. A model with an unknown cutoff makes every past date contaminated (currently every model).
- Runs that stopped (no analyst report or no verdict); these are not stored as forecasts.

Data-quality flags do not exclude a run; reports list flagged runs separately.
