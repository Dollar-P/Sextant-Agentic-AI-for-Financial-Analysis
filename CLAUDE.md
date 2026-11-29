# CLAUDE.md — instructions for Claude Code in this repo

Sextant analyses an asset, produces a probabilistic forecast and measures it against baselines. It is built plugin-first on the tested code of Funny Oracle. Read `docs/design/ARCHITECTURE.md` before any non-trivial change and `docs/design/MIGRATION.md` for the current plan. Not investment advice.

## Golden rules

1. **The old project is read-only.** `D:\funny-price-prediction-project` (added with `--add-dir`; GitHub `Dollar-P/funny-oracle`) is reference material. Never edit, move, delete, checkout branches, or run write commands there. Copy what you need into this repo.
2. **Port, don't reinvent.** When old code exists for something, port it with its tests and keep results identical. Behaviour changes go in separate commits that say so.
3. **Features are plugins, not core edits.** New sources, features, forecasters, aggregators, metrics, checks, agents, prompts, methods, stages and pipelines go under `plugins/`, `prompts/`, `pipelines/` or `config/`. If you think `core/` must change, stop, explain why, and propose a *generic* extension point.
4. **The LLM never does arithmetic.** Any derived number or label an agent needs comes from a feature plugin (with `description` and `unit`), never from the model.
5. **Every number has provenance.** Sources return `SourceResult` with `Provenance`; every tool call is snapshotted.
6. **Every plugin ships with tests** and must pass `tests/contracts/`. Invalid plugins are not loaded.
7. **Prompts are English, versioned and immutable once used.** Change one by adding the next version file.
8. **Bump plugin `version`** on any behaviour change (it changes the experiment hash).
9. **Mock LLM by default** (`MOCK_LLM=true`). Paid calls only when the user asks, with the estimated cost stated first. Local LLM calls are free but slow; run them only when asked.
10. **Secrets** live in `.env` (git-ignored): never print, log or commit them; never copy the old `.env`.
11. **No hard-coded hosts or model ids** — use `config/models.yaml` and `.env`.

## Workflow

- Keep `PROGRESS.md` current: checkpoint, done, next, open questions, and "Ideas, not scheduled".
- Work checkpoint by checkpoint, P0–P5 (`docs/design/MIGRATION.md` §3); one commit per old S step inside a checkpoint, behaviour changes (MIGRATION §2) in their own commits.
- Before every commit: `pytest -q` (plus `npm run build` in `web/` once it exists).
- Windows host: PowerShell-friendly commands; paths in config are relative to the repo root.

## Recipes

### Add a data source
1. Copy `templates/source/` → `plugins/sources/<tool_name>/`.
2. `plugin.yaml`: `tool_name`, `input_schema`, `asset_types`, `cache_ttl_s`, `requires_env`, `point_in_time`.
3. `tool.py`: `async def run(params, ctx) -> SourceResult` with full `Provenance`. Return an error result instead of raising. Keep the LLM-facing payload ≤ 2 KB (summary + last N rows) with `as_of`.
4. Tests: recorded fixture (offline) + optional `@pytest.mark.live`.
5. Grant it to agents via `tools:` in their `agent.yaml`.

### Add a feature (indicator, valuation number, behaviour measure)
1. Copy `templates/feature/` → `plugins/features/<id>/`.
2. `plugin.yaml`: `inputs`, `outputs` (each with `description` + `unit`), `params_schema`.
3. `algo.py`: pure `compute(inputs, params) -> AlgoOutput`.
4. Test against hand-computed values.
5. Expose it: add to a bundle source (e.g. `get_indicators`) or to an agent's injected features.

### Add a forecaster, aggregator, metric or check
Same pattern under `plugins/forecasters|aggregators|metrics|checks/<id>/`. Forecasters return `Forecast`; metrics return `Metric(value, n, lo, hi, label)` and must respect min-n; checks return flags and declare `on_fail`.

### Add an agent
1. Copy `templates/agent/` → `plugins/agents/<id>/`.
2. `agent.yaml`: `role`, `template`, `focus`, `model_role`, `tools` per asset type, `uses_search`, `uses_news_brief`, `methods`, `checks`, optional `output_extras`.
3. Write `focus/v1.md` with `## stock`, `## crypto`, `## gold` sections (English).
4. Add it to a pipeline's `analysts.agents` with a weight per asset type (each row sums to 1).
5. Tests: mock run returns a valid report for every asset type; prompt renders with no unknown variables.

### Add a method card
`plugins/methods/<id>.md` with front matter (`applies_to_agents`, `asset_types`, `required_features`, `version`) and a step-by-step procedure; reference it from `methods:` in an agent.

### Add an MCP server
Entry in `config/mcp_servers.yaml` (disabled by default) → test via `POST /api/connectors/{id}/test` → grant tools to agents.

### Add a pipeline stage type (e.g. future trading)
`plugins/stages/<id>/` with `stage.py: async def run(ctx, params)`, reading/writing typed `RunContext` slots and emitting events. Never edit `core/pipeline.py` for a feature.

## Lessons carried over (`LOCAL_LLM.md`, Funny Oracle history)

- Validate numeric ranges with Pydantic; LM Studio's JSON schema ignores min/max.
- Allow `null` wherever the prompt permits it, otherwise constrained decoding forces a wrong value.
- Each schema field gets a `description` with an example; the final agent turn must be JSON.
- Local: `LOCAL_CONCURRENCY=1`, timeouts 240 s, thinking off via `reasoning_effort: "none"`, preset `quick` by default.
- Deterministic labels (`signals`) beat raw numbers: prompts say "rely on these labels, never contradict them".
- Check score sign vs key-point directions in code; don't rely on the LLM.
