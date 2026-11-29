"""`record` stage: persist one run under its experiment (ARCHITECTURE §7).

Writes: experiments (get or create by config hash), runs, agent_reports, aggregates (aggregate + judge), forecasts
(primary + baselines), features (injected features + the indicator features behind quant_only). Snapshots and
llm_usage rows are already written during the run, keyed by run_id.
"""
from __future__ import annotations

import json
from typing import Any

from core import cost, experiments
from core.store import connect, run_tags


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return float(v)
    return float(v) if isinstance(v, (int, float)) else None


def forecaster_overrides(fid: str, settings) -> dict | None:
    """The settings-derived params the forecast stage passes (the per-run seed is not part of the experiment)."""
    f = settings.forecast
    if fid == "monte_carlo_gbm":
        return {"lambda": f.lambda_, "paths": f.mc_paths, "fan_points": f.fan_points}
    if fid in ("analytic_gbm", "quant_only"):
        return {"lambda": f.lambda_}
    return None


def pipeline_plugins(pipeline, registry, settings) -> list[tuple[Any, dict | None]]:
    """Every enabled plugin the pipeline can use, for any asset type, search mode or ticker.

    Runs of one pipeline configuration share one experiment whatever asset they are on, so cells can pool across
    assets (docs/evaluation_plan_v2.md §2). Disabled plugins are left out, so enabling one changes the experiment.
    """
    from core.agents import NEWS_TOOLS

    found: dict[tuple[str, str], tuple[Any, dict | None]] = {}

    def add(kind: str, pid: str, over: dict | None = None) -> None:
        p = registry.get(kind, pid)
        if p is None or not p.enabled or (kind, pid) in found:
            return
        found[(kind, pid)] = (p, over)
        m = p.manifest
        for dep in m.feature_dependencies():                    # feature:<id> inputs and agent features
            add("feature", dep)
        for spec in getattr(m, "inputs", None) or []:
            if spec.startswith("source:"):
                add_tool(spec.split(":", 1)[1].split("?", 1)[0])
        if kind == "agent":
            for tools in (*m.tools.values(), *m.research_tools.values()):
                for tool in tools:
                    add_tool(tool)
            for cid in m.checks:
                add("check", cid)
        if kind == "source" and m.id == "get_market_structure":
            add("feature", "market_structure")
        if kind == "source" and m.bundle is not None:
            for fid in m.bundle.features:
                add("feature", fid)

    def add_tool(tool: str) -> None:
        for s in registry.plugins["source"].values():
            if s.manifest.tool_name == tool:
                add("source", s.id)

    for spec in pipeline.stages:
        t, prm = spec.type, spec.params
        if t == "preload_evidence":
            add("stage", prm["plugin"])
        elif registry.get("stage", t) is not None:
            add("stage", t, prm or None)
        elif t == "data_quality":
            add("check", "data_quality", prm or None)
        elif t == "news":
            add("agent", "news_researcher")
            for tools in NEWS_TOOLS.values():
                for tool in tools:
                    add_tool(tool)
        elif t == "analysts":
            for aid in prm.get("agents", []):
                add("agent", aid)
        elif t == "aggregate":
            add("aggregator", prm["algorithm"])
        elif t == "debate":
            for turn in prm.get("turns", []):
                add("agent", turn["agent"])
        elif t == "judge":
            add("agent", "judge")
        elif t == "forecast":
            for fid in [prm["primary"], *prm.get("baselines", [])]:
                add("forecaster", fid, forecaster_overrides(fid, settings))
            if "quant_only" in prm.get("baselines", []) or prm["primary"] == "quant_only":
                add_tool("get_indicators")
    return list(found.values())


def experiment_config_of(ctx) -> dict:
    """Everything that can change results: pipeline, every plugin the pipeline can use (id@version + params),
    prompts, models, provider, effective cutoffs, think preset, temperature, settings. Asset-independent."""
    plugins = pipeline_plugins(ctx.pipeline, ctx.registry, ctx.settings)
    prompts = {}
    for p, _o in plugins:
        if p.kind == "agent":
            ref = p.manifest.research_template if ctx.data_identity and p.manifest.research_template else p.manifest.template
            prompts[p.id] = ref + (f"+focus@{p.manifest.focus}" if p.manifest.focus else "")
    from core.llm import settings as LS

    m = LS.models()
    cutoffs = {mid: (str(m.cutoff_for(mid)) if m.cutoff_for(mid) else None) for mid in set(ctx.models.values())}
    config = experiments.experiment_config(
        pipeline=ctx.pipeline.model_dump(mode="json"), plugins=plugins,
        settings=ctx.settings.model_dump(mode="json", by_alias=True), models=ctx.models, provider=ctx.provider,
        cutoffs=cutoffs, prompts=prompts, think_preset=ctx.llm.think_preset if ctx.local else None,
        temperature=ctx.llm.temperature)
    if ctx.data_identity:
        config["research_data"] = ctx.data_identity
    return config


def research_data_summary(ctx) -> dict:
    from core.sources import size

    registry = {p.manifest.tool_name: p.manifest.data_domain for p in ctx.registry.plugins["source"].values()
                if p.manifest.data_domain}
    collected = getattr(ctx.executor, "results", [])
    calls = [r for r in collected if r.name in registry]
    domain_stats = {}
    for domain, block in ctx.shared_evidence.items():
        results = [r for r in calls if registry[r.name] == domain]
        domain_stats[domain] = {"shared_items": len(block.get("items", [])), "snapshot": block.get("snapshot"),
                                "unavailable": block.get("unavailable"), "tool_calls": len(results),
                                "tool_bytes": sum(r.call.result_bytes for r in results),
                                "tool_latency_ms": round(sum(r.call.latency_ms for r in results), 1)}
    cited, resolved, numeric_flags = 0, 0, 0
    for report in ctx.ok_reports:
        audit = report.citations or {}
        cited += len(audit.get("resolved", [])) + len(audit.get("unresolved", []))
        resolved += len(audit.get("resolved", []))
        numeric_flags += sum(flag.startswith("unverified_numbers") for flag in report.flags)
    return {"profile": ctx.data_profile, "domains": domain_stats, "shared_context_bytes": size(ctx.shared_evidence),
            "citation_id_mentions": cited, "resolved_citation_ids": resolved, "numeric_flags": numeric_flags,
            "shared_preparation_calls": sum(r.call.tool in registry for r in ctx.agent_executor("shared_evidence").results),
            "enriched_agent_tool_calls": sum(t.tool in registry for rep in ctx.reports for t in rep.trace)}


def save_run(ctx) -> int:
    cfg = experiment_config_of(ctx)
    exp_id = experiments.get_or_create(cfg)
    ctx.experiment_id = exp_id
    iso = (lambda d: d.isoformat(timespec="seconds") if d else None)
    run_json = {"news": ctx.news.model_dump() if ctx.news else None, "sigma_source": ctx.sigma_source,
                "errors": ctx.errors, "debate": [d.model_dump() for d in ctx.debate],
                "verdict": ctx.verdict.model_dump() if ctx.verdict else None, "weights": ctx.weights,
                "stage_snapshots": ctx.stage_snapshots, "news_state": ctx.news_state}
    if ctx.data_identity:
        run_json["research_data"] = research_data_summary(ctx)
    if ctx.source == "api-managed":
        debate = ctx.pipeline.stage("debate")
        run_json["analysis_partial"] = bool((debate and len(ctx.debate) < len(debate.params["turns"])) or
                                           ctx.news_state.get("state") in {"failed", "degraded"})
    with connect() as conn:
        conn.execute(
            "INSERT INTO runs (run_id, experiment_id, created_at, ticker, asset_type, mode, horizon, target_time,"
            " pipeline_id, status, error, as_of, degraded_json, search_mode, models_json, think_preset, seed,"
            " tags_json, elapsed_s, cost_usd, cost_actual_usd, source, run_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ctx.run_id, exp_id, iso(ctx.started_at), ctx.ticker, ctx.asset_type, ctx.mode, ctx.horizon,
             iso(ctx.target_time), ctx.pipeline.id, "done", "; ".join(ctx.errors) or None, iso(ctx.as_of),
             json.dumps(ctx.degraded), ctx.search_mode, json.dumps(ctx.models),
             ctx.llm.think_preset if ctx.local else None, ctx.seed, json.dumps(ctx.tags or run_tags(ctx.provider)), ctx.elapsed_s,
             cost.run_cost(ctx.run_id),
             cost.run_cost_actual(ctx.run_id), ctx.source, json.dumps(run_json, default=str)))
        conn.executemany(
            "INSERT INTO agent_reports (run_id, agent, agent_version, prompt_id, model, score, confidence, report_json,"
            " flags_json, error) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(ctx.run_id, r.agent, r.agent_version, r.prompt_id, r.model, r.score, r.confidence,
              r.model_dump_json(), json.dumps(r.flags), r.error) for r in ctx.reports])
        agg = next((p.id for p, _ in ctx.used_plugins if p is not None and p.kind == "aggregator"), None)
        conn.execute("INSERT INTO aggregates (run_id, stage, plugin, s_raw, s_final, adjustment, confidence, detail_json)"
                     " VALUES (?,?,?,?,?,?,?,?)", (ctx.run_id, "aggregate", agg, ctx.s_raw, None, None, None,
                                                   json.dumps({"weights": ctx.weights,
                                                               "present": [r.agent for r in ctx.ok_reports]})))
        conn.execute("INSERT INTO aggregates (run_id, stage, plugin, s_raw, s_final, adjustment, confidence, detail_json)"
                     " VALUES (?,?,?,?,?,?,?,?)",
                     (ctx.run_id, "judge", "judge", ctx.s_raw, ctx.s_final,
                      ctx.verdict.adjustment if ctx.verdict else 0.0, ctx.confidence,
                      json.dumps({"verdict": ctx.verdict.model_dump() if ctx.verdict else None,
                                  "debate": [d.model_dump() for d in ctx.debate]})))
        for fid, (fc, primary, version, _values) in ctx.forecasts.items():
            conn.execute("INSERT INTO forecasts (run_id, forecaster, version, is_primary, price_now, p10, p50, p90,"
                         " prob_up, sigma_per_step, steps, step_label, fan_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (ctx.run_id, fid, version, int(primary), fc.price_now, fc.p10, fc.p50, fc.p90, fc.prob_up,
                          fc.sigma_per_step, fc.steps, fc.step_label, json.dumps(fc.fan)))
        rows = []
        for fid, res in (ctx.features.results.items() if ctx.features else []):
            spec = ctx.registry.get("feature", fid).manifest.outputs
            for name, v in res.values.items():
                rows.append((ctx.run_id, fid, res.version, name, _num(v),
                             None if _num(v) is not None else json.dumps(v, default=str),
                             spec[name].unit if name in spec else None, json.dumps(res.snapshot_ids)))
        for fid, values in (ctx.indicator_features or {}).items():
            p = ctx.registry.get("feature", fid)
            for name, v in values.items():
                rows.append((ctx.run_id, fid, p.manifest.version, name, _num(v),
                             None if _num(v) is not None else json.dumps(v, default=str),
                             p.manifest.outputs[name].unit if name in p.manifest.outputs else None, "[]"))
        conn.executemany("INSERT INTO features (run_id, plugin, version, name, value_num, value_text, unit,"
                         " snapshot_ids_json) VALUES (?,?,?,?,?,?,?,?)", rows)
    return exp_id
