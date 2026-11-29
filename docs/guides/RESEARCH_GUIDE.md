# Research with Sextant

Sextant supports exploratory research and forward evaluation. A saved report records the question's context, evidence and forecast. It also gives you several baselines that asked the same price question at the same decision time. Use the evidence to assess the thesis today and the outcomes to evaluate forecasts later.

## 1. Formulate a question you can check

Write down the asset, decision time, horizon, event of interest and what would change your mind. For example, ask whether NVDA is likely to finish above its recorded input over 1W and which observed conditions support a relief bounce. State which events count as relevant catalysts, which prices or releases would invalidate the thesis, and which baseline will be your comparison. Choose these criteria before the outcome.

Use **Explore** to inspect price history, source timestamps, fundamentals, rates and relevant news. Match each data point to its measurement period and units. A change of 0.15 percentage points has a different meaning from a 0.15% relative change. A year-over-year CPI figure needs its comparison month. A provider price target over a longer horizon supplies weak evidence for a one-week path on its own.

In the saved report, check **Analysts**, **Debate** and **Data & Evidence** for the reasoning behind the judge's thesis. In Standard mode, open **More research detail** for the analyst and debate views. Research mode exposes them directly. Inspect both supporting and opposing claims against their snapshots. Check the invalidation threshold against the recorded price and match each dated catalyst to a source. Read model-reported confidence as self-assessment and P(up) as an estimated probability from the saved forecast. P50 change is the median relative to the input price. The fan's P10–P90 band represents the model's central 80% distribution. [Report walkthrough](../history/R4_REPORT.md), [Observed reasoning errors](../history/MODEL_COMPARISON.md#financial-reasoning-and-evidence).

## 2. Configure and compare experiments

1. Define a reference setup before varying anything. Record the ticker set, horizon, fixed decision schedule if applicable, data definitions, baseline, and analysis to compare. Switch to **Research mode** from the sidebar or Settings to see all available configuration fields. In **Run Analysis**, choose a server-approved mode, model profile, horizon and applicable thinking preset. **Mark as a verification run** to exclude a systems check from headline results. Manual research runs remain exploratory.
2. Change one factor at a time. For a model ablation, keep the pipeline, features, prompts, forecasters and evidence policy fixed. Changing from Local to Gemini changes the provider as well as the model. It can also change Search and news tools. To isolate the analyst role within one provider, hold the judge model fixed. The CLI accepts `--provider`, `--analyst-model` and `--judge-model` on `cli.py run`. Both roles must resolve to the same provider. These flags can use real inference. Use the configured estimate and obtain separate approval before any real model trial. The managed UI uses server-owned model roles from `config/models.yaml` and profiles from `config/analysis.yaml`.
3. Use **Research Lab → Experiments** to compare the two saved configuration identities. A new pipeline definition, plugin version, model role, effective settings or prompt version can create a new experiment. Identical configuration reuses the experiment. The experiment identifies the configuration, while each run records the decision clock, snapshots and simulation seed.
4. Keep the sample scopes separate. In **History**, filter by ticker, mode, horizon, date, provider, experiment, tag and outcome. In **Evaluation**, select the same experiment. For a manual model comparison, match observations at the same decisions and compare the overlapping outcomes explicitly. There is no automatic matched model trial across experiments. [Experiment configuration](../../core/experiments.py), [Run configuration](../../core/record.py), [CLI](../../cli.py), [Managed profiles](../../config/analysis.yaml).

## 3. Preserve comparable inputs

Before launching a comparison, record the UTC decision and desired observation cutoff, latest completed bar, input price, volatility source, stable tool arguments and source revisions where available. Keep the relevant snapshots with each report and use the SQLite backup helper when archiving a research ledger. For controlled deterministic tests, use the same frozen input series, seed policy, asset universe, decision points and outcome definition for every arm.

Managed live runs fetch current provider data and have no exact saved-input replay for new inference. **Replay this run** shows saved data as events without calling a model. To compare current runs, launch as close together as practical and check the saved tool data, including news timestamps and provider Search results. Record differences in the tool set, returned results, price and volatility, data availability and seed. A shared latest price alone cannot establish equivalent evidence. The genuine Local and Gemini trial matched several core inputs and differed in news and tool behavior. [Input comparison](../history/MODEL_COMPARISON.md#configuration-and-input-comparison), [Backup helper](../../scripts/copy_dev_db.py).

## 4. Run ablations at the appropriate layer

### Use stored outputs to assess the analyst mix

Open **Evaluation → Model, loss and ablation details** in an eligible sample. The implementation computes these descriptive variants from existing saved output. It makes no new model requests.

| Variant | What it uses |
| --- | --- |
| `full` | Saved primary P(up). |
| `team_no_debate` | The pre-judge team score, without judge adjustment. |
| `single:<agent>` | The named analyst's saved score when that analyst succeeded. |
| `drop:<agent>` | Confidence-weighted score without that analyst, retaining the saved judge adjustment. |

The variants other than `full` use the analytic GBM mapping with stored volatility and horizon steps and the report's supplied lambda. The saved primary can use Monte Carlo. These are descriptive counterfactuals, and the report shows n for each variant because missing agents or aggregates can change which runs contribute. A leave-one-out score does not show how the remaining analysts or judge would have reacted during a fresh run. A separate custom pipeline with debate removed still runs its judge. [Ablation code](../../evaluation/ablation.py), [Report integration](../../evaluation/report.py), [Custom pipeline recipe](PLUGIN_GUIDE.md#assemble-a-custom-pipeline-from-existing-plugins).

### Ablate a feature with the deterministic backtester

The Python backtester exposes `BacktestConfig`, `plugin_forecaster` and `run_backtest`. Use the same data and decision points, change one feature input, and report paired results. For example, set the `rsi_zone` weight in Quant Only to zero while leaving the other weights untouched. This removes its contribution and preserves their scale. The following PowerShell example uses a recorded NVDA fixture without making network or inference requests. The overlapping decisions in this short demonstration are not an independent sample.

```powershell
@'
from core import data
from core.data.fixture_transport import FixtureTransport
from evaluation.backtest import BacktestConfig, plugin_forecaster, run_backtest

data.set_transport(FixtureTransport("tests/fixtures/sources"))
bars = data.fetch_ohlcv("NVDA", "1d", "2y").sort_index()
inputs = {"NVDA": ("stock", bars)}
config = BacktestConfig()
reference = run_backtest(plugin_forecaster("quant_only", cfg=config), inputs, config)
without_rsi = run_backtest(
    plugin_forecaster("quant_only", {"label_scores": {"rsi_zone": {"weight": 0.0}}}, cfg=config),
    inputs, config,
)
assert [(r["ticker"], r["i"]) for r in reference.rows] == [
    (r["ticker"], r["i"]) for r in without_rsi.rows
]
for result in (reference, without_rsi):
    print(len(result.rows), result.summary()["brier"])
'@ | .venv\Scripts\python.exe -
```

To try an injected feature in an analyst, use an isolated, versioned configuration with that feature enabled or disabled and compare it on matched evidence if available. Keep the original configuration and production weights intact. The Graham feature and method card demonstrate the wiring. This changes inference inputs and requires a new controlled run to observe the effect. The Lab's stored-report ablation does not remove individual model inputs. [Backtester](../../evaluation/backtest.py), [Quant Only parameters](../../plugins/forecasters/quant_only/plugin.yaml), [Graham feature](../../plugins/features/graham_number/plugin.yaml).

## 5. Evaluate actual outcomes against baselines

1. In a live-data application, open **Evaluation** and choose **Evaluate due forecasts**. The equivalent CLI command is `cli.py evaluate` against the research database in a live-data environment. Fixture prices must never be used to evaluate real outcomes. The web refresh refuses fixture mode. The outcome writer scores the primary and all stored baselines using the same actual price. Daily evaluation waits for the target bar to be final and allows for provider and calendar lag. Check the saved actual and evaluation time in **Forecast**.
2. Inspect the baseline comparisons for the appropriate experiment and horizon. **Random Walk** uses zero drift and the same volatility and horizon. **Momentum** tilts by recent return direction, and **SMA Trend** by moving-average direction. Swing also has **Quant Only** from deterministic indicator labels. The report's probability-only coin-flip reference gives Brier 0.25. Saved forecast rows preserve the baseline values from the run.
3. Read **Primary minus baseline** as a paired Brier difference on the available same-run forecasts, thinned for overlap by ticker. Negative favors the primary because lower Brier is better. Read the n and interval beside the difference. A single outcome or an interval spanning zero is weak evidence. An eligible sample is not necessarily large, representative or confirmatory.
4. Open the forecast's underlying evidence when results diverge. Distinguish a missed forecast, an unavailable actual, and a missing or degraded run. The evaluator stores actual prices and timestamps. It does not store the precise outcome bar in prior records. Keep the live ledger and separate exploratory or fixture workspaces explicit. [Outcome evaluator](../../evaluation/evaluator.py), [Paired comparisons](../../evaluation/report.py), [Evaluation plan](../evaluation_plan_v2.md).

### Interpret the metrics

Let `p` be P(up) and `y=1` only when the recorded outcome price exceeds the input price. A flat result counts in the non-up class.

| Metric | Interpretation |
| --- | --- |
| **Brier score** | Mean squared probability error `(p − y)²`. Lower is better. It measures more than directional correctness. For example, a 70% prediction of an up move scores 0.09 if up and 0.49 otherwise. |
| **Log loss** | Mean negative log probability assigned to the observed binary outcome. Lower is better. It penalizes confident wrong predictions more strongly. The implementation clips extreme probabilities for numerical stability. |
| **Directional accuracy** | Fraction of directional calls matching the outcome, with a 95% Wilson interval. P(up) exactly 0.5 is a no-call and excluded from this denominator. The configured metric thins overlapping forecasts by ticker, so its n can differ from Brier's n. |
| **P10–P90 coverage** | Fraction of actual prices lying inside the predicted central range, inclusive. The target is 80%. Always read it with interval width and sample size. An overly wide band can achieve high coverage with little precision. |
| **MAPE** | Mean absolute percentage error of the median price relative to the actual price. Lower is better. It assesses median price accuracy. |
| **Pinball loss** | Asymmetric quantile loss in return units at P10, P50 and P90. Lower is better. The mean is secondary to inspecting the individual quantiles when one side misses systematically. |
| **Reliability** | Probability bins compare mean predicted P(up) with observed up frequency and show n per bin. Tiny bins can look calibrated or miscalibrated by chance. |

Metric cells show sample size and mark insufficient data below the configured minimum, currently 30. Some estimates can be displayed before reaching it. Probability calibration code exists as a separate walk-forward analysis with a default minimum of 50 earlier outcomes. It does not replace the saved raw probabilities or imply that any current model is calibrated. [Metric plugins](../../plugins/metrics), [Calibration implementation](../../evaluation/calibration.py), [Evaluation settings](../../config/settings.yaml).

## 6. Avoid look-ahead, leakage and small-sample traps

- **Freeze the information set.** Use only data known at the decision time. For a daily bar, require the close to have completed. Use release dates and data vintages where possible. Present-day fundamentals, revised macro series, later news, a refreshed watchlist or a vendor's revised adjustment history can leak information even when the observation period looks old.
- **Separate decisions from labels.** In deterministic backtests, `PointInTimeView` exposes bars only through the decision bar. The engine alone reads the future outcome. For historical pipeline tools, the separate `PointInTimeExecutor` restricts access to historical price and indicators. Audit direct data reads, especially feature inputs using the generic `bars:` fetcher. A configured model knowledge cutoff is provenance and does not establish that a model lacks later knowledge. Avoid claims about pre-cutoff events with uncertain training exposure.
- **Validate forward.** Choose changes and sample rules before reviewing the holdout. If you tune a threshold, feature, prompt or calibration after seeing a period, reserve a later untouched period. Train calibration only on outcomes genuinely known before the scored forecast. The existing helper uses earlier target times for ordering, so confirm actual availability in your research protocol.
- **Account for dependence and selection.** Overlapping horizons and correlated assets reduce independent evidence. Use non-overlapping decisions where required and show paired sample size, missing runs and uncertainty. Avoid selecting the best result from many variants after the fact. Distinguish manual exploratory, smoke, mock and legacy records.
- **Respect the plan's limits.** Plan v2.1 leaves manual research exploratory and keeps smoke, mock and legacy runs out of headline metrics. Its preregistered confirmatory rule uses the first 30 non-overlapping scheduled pairs in each defined cell, a paired Brier interval and multiple-comparison correction. The scheduler is unimplemented. Applying a `scheduled` tag by hand cannot establish eligibility or predictive power. [Point-in-time executor](../../core/tools.py), [Leakage tests](../../tests/test_backtest.py), [Plan v2.1](../evaluation_plan_v2.md).

## Implemented and deferred

| Available now | Still requires development |
| --- | --- |
| Live and fixture data exploration, managed Local and Gemini Swing execution, and versioned saved reports with source evidence. | Exact saved-input replay for new model inference, full point-in-time fundamentals and news vintages, and automated paired multi-model experiments. |
| History and config comparison, forward outcome evaluation, descriptive ablations and deterministic price-bar backtests through Python. | A Lab backtest runner, configurable ablation UI and calibration reporting workflow with adequate evidence. |
| Run-level accounting, cost estimates and captured native Search telemetry where available. | Independently billed cost import and complete retry or provider-side billing telemetry. |
| Plan v2.1 exploratory metrics and a read-only plugin inventory. | A confirmed collection schedule requires a new preregistration before the first scheduled run. |
