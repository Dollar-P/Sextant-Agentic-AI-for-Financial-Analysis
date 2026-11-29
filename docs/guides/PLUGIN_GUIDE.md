# Extending Sextant

Use the existing plugin contracts to add trusted code and declarative configuration. The registry scans the repository when it loads, imports Python modules from plugin folders and validates their manifests. The Plugins page is a read-only view of that registry. Prompt version creation and activation have their own editor. [Contracts](../../core/contracts.py), [Registry](../../core/registry.py), [Tools API](../../api/routes/config.py).

## Development loop

1. Start on `codex/research-workspace` and set up the Python and frontend environments as described in the README. Use a disposable `SEXTANT_DB` for runs. Read the repository rules before editing.
2. Copy the matching template to the directory in the table below. Give the plugin a unique snake-case ID within its kind, name the folder exactly that ID and declare a semantic version. Keep a nearby `tests/test_*.py`. Except for method cards, the registry checks that a test file exists before loading a plugin.
3. Fill in the common manifest fields `id`, `kind`, `version`, `name`, `description` and optionally `enabled`, `params_schema` and `requires_env`. `params_schema` is an object JSON Schema. Supply defaults for every parameter as required by the validator. `requires_env` lists variable names only. Treat an absent credential as missing configuration and keep key values out of code, payloads and URLs.
4. Implement the entry point, run its unit tests and the registry contract tests, then exercise the affected run with `--mock --offline`. Restart the API to read local definitions and check **Tools → Plugin inventory**. Record the effect on experiment identity before using a changed configuration for real research. [Repository conventions](../../AGENTS.md), [Installation](../../README.md#install-on-windows), [Common manifest schema](../../core/contracts.py), [Contract tests](../../tests/contracts/test_registry.py).

| Kind | Template | Destination and entry point |
| --- | --- | --- |
| Source | [source](../../templates/source) | `plugins/sources/<id>/plugin.yaml` and `tool.py` with `async def run(params, ctx)` |
| Feature | [feature](../../templates/feature) | `plugins/features/<id>/plugin.yaml` and `algo.py` with `def compute(inputs, params)` |
| Analyst | [agent](../../templates/agent) | `plugins/agents/<id>/agent.yaml` and `focus/vN.md`. The existing agent runner handles inference. |
| Forecaster | [forecaster](../../templates/forecaster) | `plugins/forecasters/<id>/plugin.yaml` and `algo.py` with `def compute(inputs, params)` |
| Aggregator | [aggregator](../../templates/aggregator) | `plugins/aggregators/<id>/plugin.yaml` and `algo.py` with `def compute(inputs, params)` |
| Evaluation metric | [metric](../../templates/metric) | `plugins/metrics/<id>/plugin.yaml` and `algo.py` with `def compute(inputs, params)` |
| Analysis check | [check](../../templates/check) | `plugins/checks/<id>/plugin.yaml` and `algo.py` with `def compute(inputs, params)` |
| Method card | [method](../../templates/method/method.md) | `plugins/methods/<id>.md`. Markdown body and validated YAML front matter. |
| Custom stage | [stage](../../templates/stage) | `plugins/stages/<id>/plugin.yaml` and `stage.py` with `async def run(ctx, params)`. Declare `reads` and `writes` for the typed run context. |

## Add a financial data source

1. Use `plugins/sources/get_fundamentals/` as a working example. Declare the source-facing fields `tool_name`, `input_schema`, `asset_types`, `cache_ttl_s`, `point_in_time` and `payload_max_bytes`. Make the JSON Schema specific about required arguments and extra fields. Tool argument defaults belong in `input_schema`. Server-side defaults belong in `params_schema`. The runner validates the submitted arguments, then merges defaults and arguments.
2. Implement `async def run(params, ctx) -> SourceResult` in `tool.py`. Use `ctx.data` for transport-backed fetchers and `ctx.now()` for the fetch clock. The example runs the synchronous shared fetcher with `asyncio.to_thread`. Record `Provenance(source_id=..., url=..., fetched_at=..., as_of=..., params=..., point_in_time=...)`. Use a safe source link and a verified observation time where available. A fetch time cannot establish the observation time. Return `SourceResult(data=..., provenance=...)`, or use `error=` for expected failures without exposing secret values.
3. Keep the model-facing response within `ctx.budget`, around 2 KB by default. A source should choose a bounded summary or recent rows. `run_source` wraps the result as `{as_of, data}` or an error envelope and logs oversized results. The runner does not automatically trim them. Any fuller current-data view belongs in a typed API projection such as `api/market_data.py`.
4. Add fixture-driven tests for argument validation, empty data, provider failure, timestamps, provenance and size. Grant the tool to the applicable asset rows of an agent's `tools` map. A source can also be a feature input through `source:<tool>`. Enabled sources are discoverable through the in-process executor and the stdio MCP server. A source's `point_in_time` declaration alone does not add it to the historical executor, which has its own allowlist. [Working source manifest](../../plugins/sources/get_fundamentals/plugin.yaml), [Source implementation](../../plugins/sources/get_fundamentals/tool.py), [Source runner](../../core/sources.py), [Tool executors](../../core/tools.py), [MCP registration](../../mcp_server/server.py).

## Add a deterministic financial feature

1. Copy the feature template. Declare what the feature reads in `inputs` and each `outputs` key with a `description` and `unit`. For example, `graham_number` reads `source:get_fundamentals` and declares `multiplier=22.5` plus price, percentage and label outputs. It ships disabled as an extensibility example.
2. Implement a pure `compute(inputs: AlgoInputs, params: dict) -> AlgoOutput`. Read source data from `inputs.payloads[tool]`, bars with `inputs.bars(interval)`, and resolved feature dependencies from `inputs.context["features"]`. Other declared inputs include `reports` and `context`. Return `AlgoOutput(values={...})` with the declared names. Compute the financial formula and deterministic labels in code. Use an explicit null or unavailable label when inputs cannot support the calculation.
3. Depend on tool snapshots for features that require source provenance. The `FeatureComputer` resolves `source:<tool>` and optional fixed query arguments, supplies ticker context, and retains directly used snapshot IDs. The generic `bars:<interval>:<n>` spec currently fetches through the shared defaults. Slice to the required lookback yourself and use bounded point-in-time input when testing historical data. A bare `bars:` dependency is not a point-in-time guarantee.
4. Add hand-calculated and missing-input tests. Grant the feature under `features` in the appropriate `agent.yaml` asset row or integrate it intentionally into an existing source bundle. A bundle such as `get_indicators` has a declared feature list and a concrete layout in `tool.py`. Update and version the bundle when changing its saved or model-facing shape. [Graham manifest](../../plugins/features/graham_number/plugin.yaml), [Graham implementation](../../plugins/features/graham_number/algo.py), [Graham tests](../../plugins/features/graham_number/tests/test_graham_number.py), [Feature resolution](../../core/features.py), [Indicator bundle](../../plugins/sources/get_indicators/plugin.yaml).

## Add or modify an analyst

1. Start from `templates/agent/` or the existing Valuation analyst. In `agent.yaml`, set `role`, `template` such as `analyst@v2`, `focus` such as `v1`, and `model_role: analyst`. Keep `output: report` for analysts. `tools` and `features` are per-asset maps with a supported `"*"` fallback. Use only required grants. The Valuation example has separate stock, crypto and gold inputs.
2. Write an English `focus/vN.md` with nonempty `## stock`, `## crypto` and `## gold` sections. Use the existing structured `AgentOutput` contract for score, confidence, reasoning, sources, scenarios, levels and invalidation. Optional `output_extras` declares a JSON Schema for bounded additional fields. Configure `uses_search`, `uses_news_brief`, `max_turns`, `checks` and `methods` deliberately. A method card such as Graham declares `applies_to_agents`, `asset_types` and `required_features`; an unavailable required feature skips the method.
3. To change a prompt already used by a run, create the next version file under `prompts/templates/<name>/vN.md` or the agent's `focus/` directory. Keep the old file. Activate by updating the manifest reference intentionally or use **Tools → Prompt editor**, which separates creating a draft from activating it. The Bull reply follows the Bull template version.
4. Add the analyst ID under the pipeline's `analysts.agents`. Assign weights in the stock, crypto and gold rows. Each row must total 1 using nonnegative weights from the listed agents. A zero weight skips the analyst for that asset type. Test prompt rendering, parser validation, tools and failure or missing-feature cases using fake providers and mock pipelines for applicable assets. [Valuation manifest](../../plugins/agents/valuation/agent.yaml), [Active focus example](../../plugins/agents/valuation/focus/v4.md), [Agent tests](../../plugins/agents/valuation/tests/test_valuation.py), [Graham method](../../plugins/methods/graham.md), [Agent runner](../../core/agents.py), [Prompt version API](../../api/prompts.py).

## Add a forecasting algorithm

1. In `plugins/forecasters/<id>/plugin.yaml`, declare `inputs`, supported `modes` and validated parameter defaults. Copy the Random Walk example for a minimal forecaster.
2. Implement `compute(inputs, params) -> AlgoOutput(forecast=Forecast(...))`. The built-in forecast stage supplies `price_now`, `sigma_per_step`, `steps`, `step_label`, `s_final`, `mode` and `close` in `inputs.context`. It adds `signals` when the selected set includes `quant_only`. Existing ID-specific settings overrides for Monte Carlo, analytic GBM and Quant Only belong to the forecast stage. A new generic forecaster receives its manifest defaults. `Forecast` contains P10, P50, P90, `prob_up` and an optional fan with per-step arrays.
3. Select the ID as `forecast.primary` or include it once in `forecast.baselines` in a custom pipeline. Keep horizons and inputs comparable and retain established baselines for the question. Write tests for ordered finite quantiles, probabilities in range, predictable zero-tilt behavior and reproducible seeded simulation where applicable. [Random Walk manifest](../../plugins/forecasters/random_walk/plugin.yaml), [Random Walk implementation](../../plugins/forecasters/random_walk/algo.py), [Monte Carlo implementation](../../plugins/forecasters/monte_carlo_gbm/algo.py), [Forecast stage](../../core/stages/__init__.py).

## Add an aggregation method

1. Add `plugin.yaml` under `plugins/aggregators/<id>/` with `inputs: [reports, context]`. Write `compute(inputs, params) -> AlgoOutput(score=...)`. The existing stage passes `inputs.reports` and `inputs.context["weights"]`. The result is a directional score consumed by the existing debate and judge stages.
2. Test ordinary, missing and failed report cases. The shipped `weighted_mean` uses confidence-weighted scores, skips failed reports and renormalizes over the available weight. Keep that existing method intact when trying another.
3. Select the new ID in `aggregate: {algorithm: <id>}` of a custom pipeline. The built-in aggregation stage uses manifest defaults. Stored-report ablations currently use Weighted Mean when recomputing leave-one-out scores. Treat those ablations accordingly if you experiment with a different aggregator. [Aggregator manifest](../../plugins/aggregators/weighted_mean/plugin.yaml), [Aggregator code](../../plugins/aggregators/weighted_mean/algo.py), [Ablation implementation](../../evaluation/ablation.py).

## Add an evaluation metric

1. Set `inputs: [forecasts]`, `unit`, `higher_is_better`, `min_n` and parameter defaults in `plugins/metrics/<id>/plugin.yaml`. Brier score is the worked example.
2. Implement `compute(inputs, params) -> AlgoOutput(metric=metric.to_dict(), values=...)`. Use `inputs.forecasts` and return a value, n, applicable interval `lo` and `hi`, and an eligibility label through `core.stats.Metric`. Keep details in `values`. Test a hand-calculated score, empty or small samples, and stable intervals and directionality where relevant.
3. Verify discovery and call the registered metric from an isolated test or research script. The current forward report explicitly selects `evaluation/report.py::METRICS`; the deterministic backtester has a separate explicit metric list. Discovery alone does not add a new metric to Evaluation or change plan v2.1. Integrating a new headline metric later requires explicit plan and consumer changes before examining the new results. [Brier manifest](../../plugins/metrics/brier/plugin.yaml), [Brier implementation](../../plugins/metrics/brier/algo.py), [Brier tests](../../plugins/metrics/brier/tests/test_brier.py), [Evaluation report](../../evaluation/report.py), [Statistical helpers](../../core/stats.py).

## Add an analysis check

1. Declare the check's `inputs`, `on_fail` and each supported flag under `flags` in `plugins/checks/<id>/plugin.yaml`. Use a deterministic `compute(inputs, params) -> AlgoOutput(flags=[...], values=...)`; an empty flag list is a pass.
2. Attach an analyst check with its ID in the agent manifest's `checks`. The report-check context supplies the analyst report and available tool and feature text. `unverified_numbers` is an example that searches numeric mentions in existing evidence. Its flags do not verify whether the prose used the correct units or relationship.
3. Prefer `on_fail: flag` for diagnostic checks. The analyst wrapper also implements `lower_confidence`. A declaration of `retry` does not automatically create an inference retry there. Missing input and false positives belong in the tests so a flag is understandable in the saved report. [Check manifest](../../plugins/checks/unverified_numbers/plugin.yaml), [Check code](../../plugins/checks/unverified_numbers/algo.py), [Local tests](../../plugins/checks/unverified_numbers/tests/test_unverified_numbers.py), [Check dispatch](../../core/agents.py).

## Assemble a custom pipeline from existing plugins

1. Copy `pipelines/swing_default.yaml` to `pipelines/swing_no_debate.yaml` in a development workspace and set `id: swing_no_debate`. This is an example for future experiments. Keep `mode: swing`.
2. To explore the value of debate, remove only the `debate` stage from the copy. Keep the remaining order and validate that every named `required_stages` entry exists. The schema requires `analysts` and `judge`. The default pipeline also resolves the asset, checks budget, records price and volatility, aggregates, forecasts and saves. Scalp pipeline validation excludes news and debate stages. Keep the normal forecast and record stages if you need a report.
3. Run the explicit CLI below only after creating the copy. Refer to `core/config.py` for accepted stage parameters. The managed web launcher also checks the server-owned `config/analysis.yaml` allowlist. The example needs no change to real execution choices. In Tools, inspect the configured stages and use the normal mock path to verify the edited pipeline.

   ```powershell
   $env:SEXTANT_DB = "data/plugin-dev.db"
   .venv\Scripts\python.exe cli.py run NVDA swing 1W --pipeline swing_no_debate --seed 7 --mock --offline
   ```

4. Compare the saved configurations in **Research Lab → Experiments**. The distinct ID and stage definition produce a distinct experiment. Removing debate here runs a different pipeline while retaining the judge. The stored `team_no_debate` ablation instead uses the pre-judge score without running inference. [Swing pipeline](../../pipelines/swing_default.yaml), [Scalp pipeline](../../pipelines/scalp_default.yaml), [Pipeline validation](../../core/config.py), [Managed allowlist](../../config/analysis.yaml).

## Verify discovery, tests and experiment identity

From the repository root, inspect the same registry the application uses and run the contract checks.

```powershell
.venv\Scripts\python.exe -c "from core.registry import default_registry; r=default_registry(); print([(p.kind,p.id,p.version,p.enabled) for p in r.all()]); print(sorted(r.methods)); print([(p.kind,p.id,p.reason) for p in r.rejected])"
.venv\Scripts\python.exe -m pytest -q tests/contracts/ plugins/features/graham_number/tests/ plugins/agents/valuation/tests/
.venv\Scripts\python.exe -m pytest -q
```

Read-only checks on a running standard API include `GET /api/registry`, `GET /api/plugins/feature/graham_number` and `GET /api/pipelines`. Rejected entries are excluded from execution. A restart loads local edits and fresh pipeline options. Use the full suite and Chrome smoke harness when the change affects any UI or stored schema. Tests should use captured fixtures and fake providers and confirm that persisted evidence still attributes the exact source, snapshot and plugin version. [API configuration routes](../../api/routes/config.py), [Browser harness](../../scripts/ui_smoke.py), [Source fixture tools](../../core/data/fixture_transport.py).

The run writer resolves the configured pipeline, enabled plugin IDs and versions, parameter defaults and overrides, prompt references, model role IDs, provider, effective cutoffs, thinking preset, temperature and settings into canonical experiment JSON. Identical content reuses an experiment ID. A behavior change warrants a manifest version bump. Keep old prompt files, snapshots, aggregate results and forecasts intact. A per-run seed and changing market observations are recorded with the run and require a separate evidence comparison even within one experiment. Preserve and link observation time, fetch time, source, snapshot IDs, units and the distinction between current supplementary data and saved evidence. [Experiment hashing](../../core/experiments.py), [Run writer](../../core/record.py), [Read-side provenance](../../api/queries.py).
