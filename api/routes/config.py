"""Read-only views of plugins, pipelines, connectors, models and budget. Nothing here writes.

POST /registry/reload only re-reads plugins/ into memory (needed after a new prompt version is activated)."""
from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


def _plugin_summary(p) -> dict:
    m = p.manifest
    return {"kind": p.kind, "id": p.id, "version": m.version, "name": getattr(m, "display_name", None) or m.name,
            "description": getattr(m, "description", None), "enabled": p.enabled,
            "requires_env": {k: bool(os.environ.get(k)) for k in (getattr(m, "requires_env", None) or [])}}


def _method_summary(m) -> dict:
    return {"kind": "method", "id": m.id, "version": m.version, "name": m.name,
            "description": m.description, "enabled": True, "requires_env": {}}


@router.get("/registry")
def registry():
    from core.registry import default_registry

    reg = default_registry()
    return {"plugins": [_plugin_summary(p) for p in reg.all()],
            "methods": sorted(reg.methods), "method_details": [_method_summary(m) for m in reg.methods.values()],
            "rejected": [{"kind": r.kind, "id": r.id, "path": r.path.name,
                          "reason": r.reason if r.reason.startswith(("depends on feature(s)", "duplicate "))
                          else "The registry could not load this definition. Check the local manifest and startup logs."}
                         for r in reg.rejected]}


@router.post("/registry/reload")
def reload():
    from core.registry import default_registry

    reg = default_registry(reload=True)
    return {"loaded": reg.count(), "rejected": len(reg.rejected)}


@router.get("/plugins/{kind}/{pid}")
def plugin(kind: str, pid: str):
    from core.config import load_pipelines, load_settings
    from core.record import pipeline_plugins
    from core.registry import default_registry

    reg = default_registry()
    if kind == "method" and (method := reg.methods.get(pid)):
        return {**_method_summary(method), "manifest": method.model_dump(mode="json", exclude={"body"}),
                "agents": method.applies_to_agents}
    p = reg.get(kind, pid)
    if p is None:
        raise HTTPException(404, f"{kind} {pid} not loaded")
    m = p.manifest
    settings = load_settings()
    pipes = load_pipelines(stage_plugins=set(reg.plugins["stage"]))
    agents = []
    for a in reg.plugins["agent"].values():
        am = a.manifest
        if ((kind == "feature" and pid in am.feature_dependencies()) or
            (kind == "source" and any(m.tool_name in tools for tools in (*am.tools.values(), *am.research_tools.values()))) or
            (kind == "check" and pid in am.checks)):
            agents.append(a.id)
    return {**_plugin_summary(p), "manifest": m.model_dump(mode="json", by_alias=True),
            "pipelines": [pipe.id for pipe in pipes.values() if any(member is p for member, _ in pipeline_plugins(pipe, reg, settings))],
            "agents": agents, "feature_dependencies": sorted(m.feature_dependencies())}


@router.get("/pipelines")
def pipelines():
    from core.config import load_pipelines
    from core.registry import default_registry

    pipes = load_pipelines(stage_plugins=set(default_registry().plugins["stage"]))
    return {"pipelines": [p.model_dump(mode="json") for p in pipes.values()]}


@router.get("/pipelines/{pid}")
def pipeline(pid: str):
    for p in pipelines()["pipelines"]:
        if p["id"] == pid:
            return p
    raise HTTPException(404, f"pipeline {pid} not found")


@router.get("/data-providers")
def data_providers():
    from core.data.providers import Router

    data = Router()
    return {"providers": data.inventory(), "profiles": data.config.profiles,
            "routes": data.config.routes, "configuration": "config/data_providers.yaml"}


@router.get("/connectors")
def connectors():
    """config/mcp_servers.yaml, read-only (P5)."""
    from core.config import load_mcp_servers

    return {"servers": [s.model_dump(mode="json") for s in load_mcp_servers().servers], "read_only": True}


@router.get("/models")
def models(request: Request):
    """Configured prices and estimates. Managed execution choices live under /analysis/options."""
    from core.cost import BudgetGuard, observed_cost, price_for
    from core.llm import settings as LS

    m, g = LS.models(), BudgetGuard()
    out = []
    for mid, e in m.models.items():
        p = price_for(mid if mid != "local:" else "local:x")
        out.append({"id": mid, "provider": e.provider, "price_in": p["in"], "price_out": p["out"],
                    "price_search": p["search"], "cutoff": str(m.cutoff_for(mid)) if m.cutoff_for(mid) else None,
                    "est_cost_usd": {mode: round(g.estimate_usd(mode, mid if mid != "local:" else "local:x"), 4)
                                     for mode in ("swing", "scalp")},
                    "observed_costs": {mode: observed_cost(mode, {"analyst": mid}) for mode in ("swing", "scalp")}})
    return {"models": out, "default_provider": m.default_provider, "api_runs": "mock only",
            "managed_analysis": request.app.state.analysis.ready}


@router.get("/budget")
def budget():
    from core.cost import spend_summary

    return spend_summary()
