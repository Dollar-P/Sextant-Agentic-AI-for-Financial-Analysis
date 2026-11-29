# Evaluation plan — version 2

**Fixed on 2026-11-28, before any Sextant result exists.** This replaces version 1 (`docs/evaluation_plan.md`,
kept unchanged for the record).
- No rule here may change after results are seen. Any change creates `docs/evaluation_plan_v3.md` with the date and
  the reason.
- Reports state the plan version they apply.
- Everything in v1 not changed below still holds: assets, horizons, baselines, metrics, what never counts, and the
  calibration rules.

Research and education only. Not financial advice.

## 1. Why v1 had to change (stated before any result)

v1 required ≥ 30 non-overlapping evaluated forecasts per cell (experiment × mode × horizon × asset type) and a
Bonferroni correction over every comparison. Neither is achievable for swing.

**Time to 30 non-overlapping forecasts.** Overlapping horizons on one ticker are thinned to one forecast per
horizon length:

| Horizon | Per ticker | Pooled across the 6 plan tickers |
|---|---|---|
| swing 1W (7 days) | 30 × 7 = 210 days ≈ **6.9 months** | 35 days ≈ 1.1 months |
| swing 1M (30 days) | 30 × 30 = 900 days ≈ **29.6 months** | 150 days ≈ 4.9 months |
| swing 3M (91 days) | 30 × 91 = 2,730 days ≈ **89.7 months (7.5 years)** | 455 days ≈ 14.9 months |
| scalp 15m / 1h / 4h | 7.5 h / 30 h / 120 h of back-to-back runs | 1/6 of that |

**Bonferroni.** v1 compared the primary forecaster with 4 baselines and a coin flip in each of 6 assets × 6 horizons:
- k = 36 × 5 = **180** comparisons, so α/k = 0.05 / 180 = 0.00028, and the two-sided z rises from 1.96 to 3.64.
- For the same effect size that multiplies the n needed by (3.64 / 1.96)² ≈ **3.4×**: about 100 forecasts per
  cell instead of 30, i.e. ≈ 25 years for swing 3M per ticker.

## 2. Confirmatory verdicts (the only verdicts)

A verdict ("beats" / "does not beat") is given **only** in these 15 confirmatory cells, and **only** for the
comparison primary vs `random_walk`:

| Family | Cells | Count |
|---|---|---|
| Pooled across assets, per horizon | swing 1W, 1M, 3M; scalp 15m, 1h, 4h (all assets of the experiment together) | 6 |
| Scalp per asset type | scalp 15m, 1h, 4h × stock, crypto, gold | 9 |

- **k = 15** comparisons, so α/k = 0.05 / 15 = 0.0033, two-sided z = 2.94 (n inflation ≈ 2.2× instead of 3.4×).
- The rule is unchanged from v1 §3, applied with α/k: paired Brier difference, circular block bootstrap
  (1,000 resamples, seed 0), "beats" only if the mean difference < 0 **and** the (1 − α/k) CI lies entirely
  below 0.
- **Fixed sample, no peeking:** the verdict uses exactly the **first 30** evaluated, non-overlapping, *scheduled*
  forecasts of the cell (in schedule order). Until a cell has 30, it reports "interim — no verdict". Later forecasts
  are reported separately; a second confirmatory look needs a new plan version.
- Pooled cells thin overlap per ticker (a forecast on NVDA does not overlap one on BTC-USD).

## 3. Exploratory (numbers, no verdict)

- **Swing per-asset-type cells** (1W, 1M, 3M × stock, crypto, gold) are **exploratory**: metrics with CIs, labelled
  "exploratory — no verdict", whatever their n.
- **All other comparisons** (momentum, sma_trend, quant_only, coin flip) in every cell are **secondary**: reported
  with CIs, labelled "secondary — no verdict", and not counted in k.
- **Unscheduled runs** (manual `cli.py run`) are exploratory and never enter a confirmatory cell.
- Per-agent, per-model, ablation and calibration results stay descriptive (v1).

## 4. Fixed schedule for forward runs

Only runs made **on this schedule** (tag `scheduled`) count in confirmatory cells. Times are UTC, and the 6 plan
tickers (NVDA, AAPL, MSFT, BTC-USD, ETH-USD, GC=F) are run at every slot.

| Horizon | Slot | Non-overlap | 30 in a pooled cell | 30 in the smallest per-type cell (gold, 1 ticker) |
|---|---|---|---|---|
| swing 1W | every Monday 21:30 (after the NYSE close) | weekly | 5 weeks | — (exploratory) |
| swing 1M | first Monday of each month 21:30 | monthly | 5 months | — (exploratory) |
| swing 3M | first Monday of Jan / Apr / Jul / Oct 21:30 | quarterly | 5 quarters | — (exploratory) |
| scalp 15m, 1h, 4h | every weekday (Mon–Fri) 15:00, inside NYSE hours in EST and EDT | daily | 5 weekdays | 30 weekdays |

- **A slot that fails or is skipped is recorded as missing.** It is never re-run later, and no slot is added after
  seeing results.
- Each provider / model configuration is its own experiment. The local model is refused for scalp, so local can only
  serve swing.

**Cost of the schedule** (gemini-3.5-flash-lite; Funny Oracle's observed averages: swing ≈ $0.027, scalp ≈ $0.008
per run):
- Scalp: 18 runs per weekday ≈ $0.15 per weekday (budget-guard ceiling $0.90), so 30 weekdays ≈ $4.4 (ceiling $27).
- Swing 1W: 6 runs ≈ $0.16 per week.
- This exceeds the current BUDGET_THB of ฿100 (≈ $3). **The schedule starts only after an explicit budget
  approval.** Until then no confirmatory cell can fill.

## 5. Smoke tests

Runs tagged `smoke` check that the system works end to end with real models. They are excluded from every cell and
every headline number, carry **no verdict**, and appear only in a "Smoke tests" section of the report with their
own outcomes. The 4 approved runs of 2026-11-28 (NVDA, BTC-USD, GC=F swing 1M; BTC-USD scalp 15m) are smoke tests.

---

## Addendum v2.1 (2026-11-28)

**Version marker: v2.1.** This adds one fact to v2 and changes no rule. It is recorded before any scheduled or
confirmatory result exists; the only results so far are four smoke runs, which carry no verdict.

- Sextant is an exploratory, non-serious project. The total budget stays **฿100** (BUDGET_THB). **No scheduler is
  built** and the fixed schedule of §4 will not be run; its cost estimate is not a budget option.
- Only runs made on the §4 schedule (tag `scheduled`) enter a confirmatory cell (§2). Without the schedule **no
  confirmatory cell can fill, so no cell can reach a verdict**.
- **All results are exploratory**: manual runs (`python cli.py run …`, untagged) appear only in the exploratory
  section with numbers and CIs. Smoke runs (tag `smoke`) appear only in the smoke-test section. Neither carries a
  verdict.
- Paid runs stay manual. Each one needs an explicit approval with its cost estimate, and is capped with
  `--max-run-usd` (the run stops before the next LLM call once it has spent its cap).
- If a schedule is ever built, confirmatory evaluation needs a new plan version (v3) written before its first
  scheduled run.
