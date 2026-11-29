"""Pipeline runner: executes pipelines/<id>.yaml stage by stage (replaces Funny Oracle orchestrator.run_prediction).

    ctx = await run_pipeline("swing_default", "NVDA", "1M", provider="mock")

- Built-in stage types live in core/stages; custom ones are stage plugins (plugins/stages/<id>/stage.py). A new
  stage never needs this file changed.
- Models: the provider's defaults per role and mode (config/models.yaml), with per-run overrides; one provider per
  run, as in Funny Oracle.
- Failure policy: a failed agent is absent (handled in the analysts stage). A failed *required* stage aborts the
  run with an `error` event. Any other failed stage emits a non-fatal `error` event and the run continues.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from core import cost
from core.config import ConfigError, Pipeline, load_pipelines, load_settings
from core.context import RunContext
from core.events import EventSink, OnEvent
from core.features import FeatureComputer
from core.llm import LLM
from core.llm.gateway import ExecutionStopped
from core.llm import settings as LS
from core.registry import Registry, default_registry
from core.stages import BUILTIN, SCALP_LOCAL_REFUSAL

log = logging.getLogger(__name__)


def resolve_models(provider: str, mode: str, overrides: dict[str, str] | None = None) -> dict[str, str]:
    """Provider defaults per role, then per-run overrides; every model must belong to the run's provider."""
    m = LS.models()
    overrides = {k: v for k, v in (overrides or {}).items() if v}
    try:
        models = m.default_models(provider, mode)
    except ConfigError:
        if not {"analyst", "judge"} <= set(overrides):
            raise
        models = {}
    models.update(overrides)
    for role, mid in models.items():
        if m.provider_for(mid) != provider:
            raise ValueError(f"{role} model {mid!r} is not a {provider} model; one provider per run")
    return models


async def run_pipeline(pipeline: str | Pipeline, ticker: str, horizon: str, *, provider: str | None = None,
                       models: dict[str, str] | None = None, llm: LLM | None = None, executor: Any = None,
                       seed: int | None = None, as_of: datetime | None = None, on_event: OnEvent | None = None,
                       run_id: str | None = None, think_preset: str | None = None, temperature: float | None = None,
                       save: bool = True, registry: Registry | None = None, source: str = "cli",
                       tags: list[str] | None = None, max_run_usd: float | None = None, checkpoint=None,
                       settings=None, data_profile: str | None = None, data_config=None) -> RunContext:
    t0 = time.perf_counter()
    run_id = run_id or uuid.uuid4().hex
    events = EventSink(on_event, run_id)
    try:
        reg = registry or default_registry()
        settings = settings if settings is not None else load_settings()
        if isinstance(pipeline, str):
            stage_ids = set(reg.plugins["stage"])
            pipes = load_pipelines(stage_plugins=stage_ids)
            if pipeline not in pipes:
                raise ValueError(f"unknown pipeline {pipeline!r} (have {sorted(pipes)})")
            pipeline = pipes[pipeline]
        mode = pipeline.mode
        if horizon not in settings.horizons[mode]:
            raise ValueError(f"horizon for {mode} must be one of {list(settings.horizons[mode])}")
        prov = (llm.provider if llm else None) or provider or (
            LS.models().provider_for(models["analyst"]) if models and models.get("analyst") else LS.default_provider())
        prov = {"local": "openai_compat"}.get(prov, prov)
        if prov == "openai_compat" and mode == "scalp":
            raise ValueError(SCALP_LOCAL_REFUSAL)
        if as_of is not None:
            if mode != "swing":
                raise ValueError("backtest mode (as_of) supports swing only")
            if executor is None:
                raise ValueError("backtest mode needs a point-in-time executor (core.tools.PointInTimeExecutor)")
            as_of = as_of.astimezone(timezone.utc)
        resolved = resolve_models(prov, mode, models)
        if llm is None:
            llm = LLM(prov, run_id=run_id, think_preset=think_preset,
                      temperature=settings.temperature if temperature is None else temperature)
        else:
            if think_preset:
                llm.think_preset = think_preset
            if temperature is not None:
                llm.temperature = temperature
        llm.run_id, llm.events = run_id, events
        llm.guard.run_id = run_id
        if max_run_usd is not None:
            llm.guard.run_cap_usd = max_run_usd
        if executor is None:
            from core.tools import SourceExecutor

            executor = SourceExecutor(reg, run_id=run_id)
        ctx = RunContext(run_id=run_id, pipeline=pipeline, ticker=ticker, mode=mode, horizon=horizon, provider=prov,
                         models=resolved, llm=llm, executor=executor, registry=reg, settings=settings, events=events,
                         as_of=as_of, seed=seed, save=save, source=source)
        from core.store import run_tags
        from core.data.providers import Router

        data_router = Router(data_config) if data_profile is not None else None
        if data_router is not None:
            profile = data_router.config.profiles.get(data_profile)
            if profile is None:
                raise ValueError(f"unknown data profile {data_profile!r}")
            ctx.data_profile = data_profile
            ctx.data_identity = data_router.identity(data_profile)
            ctx.data_domains = profile.domains

        ctx.tags = run_tags(prov, tags)
        for spec in pipeline.stages:
            if checkpoint:
                checkpoint()
            if spec.type == "resolve_asset":
                await BUILTIN["resolve_asset"](ctx, spec.params)
                if data_router is not None:
                    from copy import copy

                    from core.sources import SourceContext
                    from core.tools import PointInTimeExecutor, SourceExecutor

                    source_ctx = SourceContext(settings=settings, now=lambda: ctx.now, data_router=data_router,
                                               as_of=ctx.as_of, research_domains=ctx.data_domains,
                                               ticker=ctx.ticker, asset_type=ctx.asset_type)
                    if isinstance(executor, PointInTimeExecutor):
                        if executor.as_of != ctx.as_of or executor.ticker != ctx.ticker:
                            raise ValueError("point-in-time executor must match the run cutoff and asset")
                        executor = copy(executor)
                        executor.results = []
                        executor.research = SourceExecutor(reg, source_ctx, run_id=run_id if save else None,
                                                           only={p.manifest.tool_name for p in reg.plugins["source"].values()
                                                                 if p.manifest.data_domain and p.manifest.point_in_time})
                    elif isinstance(executor, SourceExecutor) and ctx.as_of is None:
                        executor = SourceExecutor(reg, source_ctx, run_id=run_id if save else None, only=executor.only)
                    else:
                        raise ValueError("enriched research requires an in-process source or point-in-time executor")
                    ctx.executor = executor
                minutes = settings.horizons[mode][horizon].minutes
                ctx.features = FeatureComputer(reg, executor, {
                    "ticker": ctx.ticker, "asset_type": ctx.asset_type, "mode": mode, "interval": ctx.interval,
                    "now": ctx.now.isoformat(timespec="seconds"), "horizon_minutes": minutes})
                continue
            if spec.type == "preload_evidence" and not ctx.data_domains:
                continue
            if spec.type != "budget_check":
                await events.emit("stage", name=spec.type)
            fn = BUILTIN.get(spec.type)
            params = spec.params
            if fn is None:
                stage_id = params["plugin"] if spec.type == "preload_evidence" else spec.type
                params = {} if spec.type == "preload_evidence" else params
                plugin = reg.get("stage", stage_id)
                if plugin is None or not plugin.enabled:
                    raise ValueError(f"pipeline stage {stage_id!r} is unavailable")
                fn = plugin.module.run
                ctx.used_plugins.append((plugin, params or None))
            if spec.type == "record":
                ctx.elapsed_s = round(time.perf_counter() - t0, 3)
            try:
                await fn(ctx, params)
            except (cost.BudgetExceeded, ExecutionStopped):
                raise
            except Exception as e:
                if spec.type in pipeline.required_stages or spec.type in ("forecast", "record"):
                    raise
                log.exception("stage %s failed; continuing", spec.type)
                ctx.errors.append(f"{spec.type}: {type(e).__name__}: {e}"[:300])
                await events.emit("error", message=ctx.errors[-1], fatal=False, kind="stage")
        ctx.elapsed_s = round(time.perf_counter() - t0, 1)
        await ctx.cost_update()
        await events.emit("stage", name="done")
        primary = next(v[0] for v in ctx.forecasts.values() if v[1])
        await events.emit("run_done", run_id=run_id, experiment_id=ctx.experiment_id, s_final=ctx.s_final,
                          forecast=primary.model_dump(mode="json"), cost_usd=cost.run_cost(run_id))
        return ctx
    except cost.BudgetExceeded as e:
        await events.emit("error", message=str(e), fatal=True, kind="budget")
        raise
    except ExecutionStopped:
        raise
    except Exception as e:
        await events.emit("error", message=f"{type(e).__name__}: {e}"[:400], fatal=True, kind="error")
        raise
