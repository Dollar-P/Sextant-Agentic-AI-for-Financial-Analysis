"""Server-owned launch terms. Resolving and estimating requires no provider calls."""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from api.market_data import data_mode
from api.routes.market import _symbol
from api.routes.runs import RunRequest, _validate
from core import ROOT, cost, store
from core.agents import load_template
from core.asset import classify
from core.config import Pipeline, Settings, load_pipelines, load_settings, read_yaml
from core.llm import settings as ls
from core.pipeline import resolve_models
from core.record import pipeline_plugins
from core.registry import Registry, default_registry


class AnalysisError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    provider: Literal["openai_compat", "gemini"]
    pipelines: list[str] = Field(min_length=1)
    thinking_presets: list[Literal["quick", "deep"]] = Field(default_factory=list)
    stop_usd: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profiles: list[Profile]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str = Field(min_length=1, max_length=100)
    mode: Literal["swing", "scalp"]
    horizon: str = Field(min_length=1, max_length=16)
    profile_id: str = Field(min_length=1, max_length=40)
    pipeline_id: str | None = Field(default=None, max_length=60)
    think_preset: Literal["quick", "deep"] | None = None
    purpose: Literal["research", "smoke"] = "research"
    data_profile: str | None = Field(default=None, max_length=40)


@dataclass(frozen=True)
class Launch:
    terms: dict
    fingerprint: str
    pipeline: Pipeline
    settings: Settings
    registry: Registry
    prompts: dict
    data_config: object | None = None


def enabled(name: str) -> bool:
    return os.environ.get(name) == "1"


def policy(profile: Profile, can_execute: bool, fixture_test: bool) -> str | None:
    if not can_execute:
        return "Real execution is disabled on this server."
    if data_mode() == "fixture" and not fixture_test:
        return "Real execution requires provider market data mode."
    if profile.provider == "gemini":
        if not enabled("SEXTANT_ANALYSIS_GEMINI_SOFT_STOP"):
            return "Gemini requires explicit server opt-in to the tracked spending stop."
        if not (os.environ.get("GEMINI_API_KEY") or "").strip() and not fixture_test:
            return "Gemini credentials are not configured."
        if profile.stop_usd is None or profile.thinking_presets:
            return "Gemini profile limits are incomplete."
    else:
        try:
            local = urlsplit(ls.local_base_url())
            if (local.scheme not in {"http", "https"} or not local.hostname
                    or local.username or local.password or local.query or local.fragment):
                raise ValueError
        except ValueError:
            return "Set a valid HTTP(S) local model endpoint in the server configuration."
        if not profile.thinking_presets:
            return "The local profile has no execution presets."
    return None


def _profiles() -> dict[str, Profile]:
    configs = Rules.model_validate(read_yaml(ROOT / "config" / "analysis.yaml")).profiles
    profiles = {p.id: p for p in configs}
    if len(profiles) != len(configs) or "mock" in profiles:
        raise AnalysisError(503, "configuration_invalid", "Server execution profile IDs are invalid.")
    return profiles


def _models(profile, pipeline):
    models = resolve_models(profile.provider, pipeline.mode)
    if profile.provider == "gemini" and any(
        (entry := ls.models().models.get(model.removeprefix("models/"))) is None or entry.provider != "gemini"
        or not (cost.price_for(model)["in"] > 0 and cost.price_for(model)["out"] > 0)
        for model in models.values()
    ):
        raise AnalysisError(503, "pricing_unverified", "Gemini requires exact model IDs with configured nonzero token prices.")
    return models


def choices(can_execute: bool, fixture_test: bool) -> dict:
    pipes = load_pipelines(stage_plugins=set(default_registry().plugins["stage"]))
    settings = load_settings()
    mock = {"id": "mock", "label": "Scripted mock", "provider": "mock", "disabled_reason": None,
            "thinking_presets": [], "pipelines": [{"id": p.id, "mode": p.mode,
                                                   "horizons": list(settings.horizons[p.mode]),
                                                   "models": resolve_models("mock", p.mode)} for p in pipes.values()]}
    items = [mock]
    for profile in _profiles().values():
        reason = policy(profile, can_execute, fixture_test)
        allowed = []
        for key in profile.pipelines:
            try:
                pipe = pipes[key]
                models = _models(profile, pipe)
            except (KeyError, ValueError, AnalysisError):
                continue
            allowed.append({"id": key, "mode": pipe.mode, "horizons": list(settings.horizons[pipe.mode]), "models": models})
        items.append({"id": profile.id, "label": profile.label, "provider": profile.provider,
                      "disabled_reason": reason or (None if allowed else "No compatible pipeline is configured."),
                      "thinking_presets": profile.thinking_presets, "pipelines": allowed})
    from core.data.providers import configuration

    return {"data_mode": data_mode(), "default_profile": "mock", "profiles": items,
            "data_profiles": list(configuration().profiles)}


def _remaining(guard: cost.BudgetGuard, basis: str) -> float:
    try:
        return guard.budget_usd - cost.spent_usd(basis)
    except store.MissingDatabase:
        return guard.budget_usd


def _call_scope(pipe, symbol, provider) -> dict:
    params = pipe.stage("analysts").params
    active = [a for a in params["agents"] if params["weights"].get(classify(symbol), {}).get(a, 0) > 0]
    debate, news, judge = (pipe.stage(stage) for stage in ("debate", "news", "judge"))
    turns = ls.local_int("LOCAL_MAX_TURNS") if provider == "openai_compat" else params["max_turns"]
    repair = ls.local_int("LOCAL_VALIDATION_RETRIES") if provider == "openai_compat" else 2
    probes = 2 if news and news.params["search"] == "auto" and ls.search_enabled() and provider == "gemini" else 0
    analyst_calls = len(active) * (turns + 1 + repair) + (news.params["max_turns"] + 1 + repair if news else 0) + probes
    judge_calls = (len(debate.params["turns"]) * (debate.params["max_turns"] + 1 + repair) if debate else 0)
    judge_calls += judge.params["max_turns"] + 1 + repair
    return {"analysts": active, "debate_turns": len(debate.params["turns"]) if debate else 0, "judge": True,
            "news": bool(news), "possible_probes": probes, "analyst_call_scope": analyst_calls,
            "judge_call_scope": judge_calls, "grounding_possible": provider == "gemini" and bool(news) and
            (ls.search_enabled() or news.params["search"] in {"grounded", "news_search"})}


def resolve(selection: Selection, can_execute: bool, fixture_test: bool) -> Launch:
    profile = _profiles().get(selection.profile_id)
    if profile is None:
        raise AnalysisError(422, "unknown_profile", "Select a server-approved real profile.")
    if reason := policy(profile, can_execute, fixture_test):
        raise AnalysisError(403, "execution_disabled", reason)
    symbol = _symbol(selection.ticker)
    pid = _validate(RunRequest(ticker=symbol, mode=selection.mode, horizon=selection.horizon, pipeline=selection.pipeline_id))
    if pid not in profile.pipelines:
        raise AnalysisError(422, "pipeline_unsupported", "The selected profile does not support this pipeline.")
    registry = default_registry()
    pipe = load_pipelines(stage_plugins=set(registry.plugins["stage"]))[pid]
    if pipe.mode == "scalp" and profile.provider == "openai_compat":
        raise AnalysisError(422, "pipeline_unsupported", "Local profiles support Swing only.")
    if not pipe.stage("record") or not pipe.stage("forecast"):
        raise AnalysisError(422, "pipeline_unsupported", "This pipeline cannot produce a saved forecast.")
    models = _models(profile, pipe)
    preset = selection.think_preset or next(iter(profile.thinking_presets), None)
    if preset and preset not in profile.thinking_presets:
        raise AnalysisError(422, "unsupported_parameter", "This thinking preset is unavailable for the selected profile.")
    settings = load_settings()
    data_config, data_identity = None, None
    if selection.data_profile is not None:
        from core.data.providers import Router

        data_router = Router()
        if selection.data_profile not in data_router.config.profiles:
            raise AnalysisError(422, "unknown_data_profile", "Select a configured research data profile.")
        data_config = data_router.config
        data_identity = data_router.identity(selection.data_profile)
    scope = _call_scope(pipe, symbol, profile.provider)
    paid = profile.provider == "gemini"
    guard = cost.BudgetGuard()
    basis = "tracked" if paid else cost.budget_basis()
    if paid and (not math.isfinite(guard.budget_thb) or guard.budget_thb <= 0 or not math.isfinite(cost.usd_thb()) or cost.usd_thb() <= 0):
        raise AnalysisError(422, "budget_configuration", "Set a valid positive budget and conversion rate.")
    with store.readonly_scope():
        remaining = _remaining(guard, basis)
        estimate = 0.0
        base = search_allowance = 0.0
        if paid:
            p = {role: cost.price_for(mid) for role, mid in models.items()}
            ratios = [(p[role]["in"] + p[role]["out"]) / (p["analyst"]["in"] + p["analyst"]["out"])
                      for role in ("analyst", "judge")]
            a, j = scope["analyst_call_scope"], scope["judge_call_scope"]
            estimate = max(guard.estimate_usd(pipe.mode, models["analyst"]), ls.models().default_estimate_usd[pipe.mode])
            estimate *= max(1, (a * ratios[0] + j * ratios[1]) / (a + j))
            base = estimate
            if scope["grounding_possible"]:
                search_allowance = a * p["analyst"]["search"] / 4  # planning assumption, not an upper bound
                estimate += search_allowance
            estimate = math.ceil(estimate * 10000) / 10000
        observed = cost.observed_cost(pipe.mode, models, pipe.id)
    terms = {"ticker": symbol, "mode": pipe.mode, "horizon": selection.horizon, "pipeline_id": pid,
             "profile_id": profile.id, "profile_label": profile.label, "provider": profile.provider, "models": models,
             "data_mode": data_mode(), "think_preset": preset, "purpose": selection.purpose,
             "call_scope": scope, "availability": "configured_unverified", "estimated_usd": estimate,
             "cost_components": {"base_usd": base, "search_allowance_usd": search_allowance,
                                 "rounding_usd": max(0.0, estimate - base - search_allowance)},
             "observed_cost": observed,
             "budget_usd": round(guard.budget_usd, 4), "remaining_usd": round(max(0, remaining), 4),
             "stop_usd": profile.stop_usd if paid else None, "budget_basis": basis,
             "budget_ok": not paid or estimate <= min(profile.stop_usd, remaining)}
    if selection.data_profile:
        terms["data_profile"] = selection.data_profile
    # Bound to effective inputs and exact template content. Secrets are never persisted or returned.
    templates = {}
    for plugin, _ in pipeline_plugins(pipe, registry, settings):
        if plugin.kind == "agent":
            ref = plugin.manifest.template
            templates[ref] = load_template(ref)
            if data_identity and plugin.manifest.research_template:
                research_ref = plugin.manifest.research_template
                templates[research_ref] = load_template(research_ref)
                if plugin.id == "bull" and pipe.stage("debate"):
                    research_reply = "bull_reply@" + research_ref.split("@", 1)[1]
                    templates[research_reply] = load_template(research_reply)
            if plugin.id == "bull" and pipe.stage("debate"):
                reply = "bull_reply@" + ref.split("@")[1]
                templates[reply] = load_template(reply)
            templates[plugin.id + ":focus"] = plugin.focus_text
    material = ({k: v for k, v in terms.items() if k not in {"remaining_usd", "budget_ok", "observed_cost"}},
                profile.model_dump(), pipe.model_dump(), settings.model_dump(), ls.models().model_dump(mode="json"),
                (ROOT / "config" / "models.yaml").read_text(encoding="utf-8"), templates,
                [(p.kind, p.id, p.manifest.model_dump(mode="json")) for p, _ in pipeline_plugins(pipe, registry, settings)],
                {name: ls.local(name) for name in ("LOCAL_BASE_URL", "LOCAL_MAX_TURNS", "LOCAL_TIMEOUT_S",
                                                    "LOCAL_MAX_TOKENS_THINK", "LOCAL_MAX_TOKENS_FAST", "LOCAL_VALIDATION_RETRIES")}
                if not paid else hashlib.sha256((os.environ.get("GEMINI_API_KEY") or "").encode()).hexdigest(),
                cost.budget_thb(), cost.usd_thb(), data_identity)
    fingerprint = hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest()
    return Launch(terms, fingerprint, pipe, settings, registry, templates, data_config)
