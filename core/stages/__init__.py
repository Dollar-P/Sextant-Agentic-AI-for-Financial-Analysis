"""Built-in pipeline stages, ported from Funny Oracle orchestrator.py (`_run`), one function per stage type.

    async def stage(ctx: RunContext, params: dict) -> None

Stages read and write typed slots on RunContext and emit events. Behaviour is unchanged from Funny Oracle unless
noted:
- data_quality runs for every run and only flags (MIGRATION D5);
- forecast adds the baseline forecasters (D1);
- analysts / judge receive injected features (D4 extension point);
- the debate uses the judge model with the analyst thinking level (D2).
"""
from __future__ import annotations

import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

import core.data as data
from core.agents import AgentContext, Analyst, Judge, NewsResearcher, run_debate
from core.asset import classify, normalize
from core.contracts import AgentReport, AlgoInputs, Provenance
from core.llm import settings as LS
from core.stats import sigma_horizon_per_step, sigma_per_bar

log = logging.getLogger(__name__)

SCALP_LOCAL_REFUSAL = ("Local models are too slow for Scalp mode (a 15-minute horizon would be over before the run "
                       "ends). Use Swing, or pick a cloud model for Scalp.")

Stage = Callable[[Any, dict], Awaitable[None]]


class RequiredStageFailed(RuntimeError):
    """A required stage produced nothing usable: the run stops and no forecast is stored."""


# --- resolve_asset / budget_check ----------------------------------------------------------------------------------

async def resolve_asset(ctx, params: dict) -> None:
    ctx.ticker = normalize(ctx.ticker)
    ctx.asset_type = classify(ctx.ticker)
    ctx.steps = ctx.settings.steps(ctx.mode, ctx.horizon, ctx.asset_type)
    ctx.weights = ctx.stage_params("analysts").get("weights", {}).get(ctx.asset_type, {})


async def budget_check(ctx, params: dict) -> None:
    est = ctx.llm.guard.check_prediction(ctx.mode, ctx.models["analyst"])       # before any API call
    ctx.est_cost_usd = est
    await ctx.events.emit("run_started", ticker=ctx.ticker, asset_type=ctx.asset_type, mode=ctx.mode,
                          horizon=ctx.horizon, models=ctx.models, agents=ctx.active_agents(), weights=ctx.weights,
                          est_cost_usd=est, budget_thb=ctx.llm.guard.budget_thb, mock=ctx.provider == "mock",
                          pipeline=ctx.pipeline.id, think_preset=ctx.llm.think_preset if ctx.local else None)


# --- price_and_sigma ------------------------------------------------------------------------------------------------

async def _scalp_sigma(ctx, minutes: int, steps: int, fallback: float, fallback_source: str) -> tuple[float, str]:
    """σ per step from horizon-scale returns over a longer lookback (settings sigma.scalp_horizon_returns)."""
    spec = ctx.settings.sigma.scalp_horizon_returns.get(ctx.horizon)
    if not spec:
        return fallback, fallback_source
    try:
        df = await asyncio.to_thread(data.fetch_ohlcv, ctx.ticker, spec.interval, spec.period)
        s = sigma_horizon_per_step(df["Close"], minutes, steps, ctx.settings.sigma.min_horizon_returns)
    except Exception as e:  # data hiccup → keep the per-bar estimate
        log.warning("horizon σ for %s %s failed: %s", ctx.ticker, ctx.horizon, e)
        s = None
    if s is None:
        return fallback, fallback_source + " (horizon-scale fallback)"
    return s, f"{ctx.horizon} returns from {spec.interval} bars over {spec.period}"


async def price_and_sigma(ctx, params: dict) -> None:
    hz = ctx.settings.horizons[ctx.mode][ctx.horizon]
    lookback = params.get("lookback") or ctx.settings.sigma.lookback[ctx.mode]
    if ctx.as_of is None:
        px = await asyncio.to_thread(data.fetch_ohlcv, ctx.ticker, hz.interval, lookback)
    else:  # point in time: only bars whose close was final at as_of, then the same window
        pit = ctx.settings.point_in_time
        px = (await asyncio.to_thread(ctx.executor.bars)).tail(pit.window_bars)
        if len(px) < pit.min_bars:
            raise ValueError(f"not enough history before {ctx.as_of.date()} for {ctx.ticker}")
    ctx.bars = px
    ctx.sigma = sigma_per_bar(px["Close"])
    ctx.price_now = float(px["Close"].iloc[-1])
    ctx.sigma_source = f"per-bar {hz.interval} over {lookback}"
    if ctx.mode == "scalp" and params.get("horizon_scale"):
        ctx.sigma, ctx.sigma_source = await _scalp_sigma(ctx, hz.minutes, ctx.steps, ctx.sigma, ctx.sigma_source)
    _snapshot_price(ctx, px, hz.interval, lookback)


def _snapshot_price(ctx, px, interval: str, lookback: str) -> None:
    """Provenance for price_now and sigma (ctx.snapshot): the bars' summary, not the bars (they are re-fetchable)."""
    last = px.index[-1].to_pydatetime()
    args = {"ticker": ctx.ticker, "interval": interval, "period": lookback,
            **({"as_of": ctx.as_of.isoformat(timespec="seconds")} if ctx.as_of else {})}
    payload = {"as_of": last.isoformat(timespec="seconds"), "data": {
        "ticker": ctx.ticker, "interval": interval, "period": lookback, "bars": len(px),
        "first_bar": px.index[0].to_pydatetime().isoformat(timespec="seconds"),
        "last_bar": last.isoformat(timespec="seconds"), "price_now": ctx.price_now,
        "sigma_per_step": ctx.sigma, "sigma_source": ctx.sigma_source}}
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{ctx.ticker}/history",
                      fetched_at=datetime.now(timezone.utc), as_of=last, params=args, point_in_time=True)
    ctx.snapshot("price_and_sigma", "price_and_sigma", args, payload, prov)


# --- data_quality (flags only, D5) ----------------------------------------------------------------------------------

async def data_quality(ctx, params: dict) -> None:
    p = ctx.registry.get("check", "data_quality")
    if p is None or not p.enabled:
        return
    interval = ctx.settings.horizons[ctx.mode][ctx.horizon].interval
    c = {"bars": ctx.bars, "mode": ctx.mode, "interval": interval, "asset_type": ctx.asset_type, "now": ctx.as_of}
    ctx.degraded = p.module.compute(AlgoInputs(context=c), {**p.manifest.default_params(), **params}).flags
    for f in ctx.degraded:
        await ctx.events.emit("check_flag", check="data_quality", flag=f)
    ctx.used_plugins.append((p, params or None))


# --- news ----------------------------------------------------------------------------------------------------------

async def search_mode(ctx, requested: str = "auto") -> str:
    """grounded | news_search | news_web | news_tool | off (Funny Oracle orchestrator._search_mode)."""
    if requested != "auto":
        return requested
    if ctx.mode != "swing" or ctx.as_of is not None:
        return "off"  # scalp: latency first; backtest: search and news are not point in time
    if ctx.local:
        return "news_web"  # no grounding: News Researcher with the web_search / fetch_url tools
    if not LS.search_enabled():
        return "news_tool"
    if await ctx.llm.supports(ctx.models["analyst"], "search+functions"):
        return "grounded"
    if await ctx.llm.supports(ctx.models["analyst"], "search"):
        return "news_search"
    return "news_tool"


async def news(ctx, params: dict) -> None:
    requested = params.get("search", "auto")
    if ctx.as_of is not None:
        ctx.search_mode = "off"
        ctx.news_state = {"state": "unavailable", "reason": "historical_news_unavailable"}
        await ctx.events.emit("news_state", **ctx.news_state)
        return
    enriched = "news" in ctx.data_domains and requested != "off"
    ctx.search_mode = "news_timeline" if enriched else await search_mode(ctx, requested)
    if ctx.search_mode not in ("news_search", "news_tool", "news_web", "news_timeline"):
        ctx.news_state = {"state": "skipped", "reason": "analyst_grounding" if ctx.search_mode == "grounded" else "disabled"}
        await ctx.events.emit("news_state", **ctx.news_state)
        return
    plugin = ctx.registry.get("agent", "news_researcher")
    mode = {"news_search": "search", "news_tool": "tool", "news_web": "web", "news_timeline": "timeline"}[ctx.search_mode]
    nr = NewsResearcher(plugin, ctx.llm, ctx.models["analyst"], ctx.agent_executor("news_researcher"), mode,
                        max_turns=params.get("max_turns", 3), thinking=LS.thinking("analyst"))
    if enriched:
        await ctx.events.emit("agent_started", agent="news_researcher")
    ctx.news_state = {"state": "failed", "reason": "invocation_interrupted"}
    brief, res = await nr.run(ctx.agent_ctx())
    ctx.used_plugins.append((plugin, None))
    if res.error:
        log.warning("News Researcher failed: %s", res.error)
    ctx.news = brief
    state = "failed" if res.error or brief is None else "degraded" if not brief.bullets or (enriched and not ctx.shared_evidence.get("news", {}).get("items")) else "completed"
    ctx.news_state = {"state": state, "reason": "model_output_unavailable" if state == "failed" else "limited_evidence" if state == "degraded" else None,
                      "model": res.model, "trace": [call.model_dump(mode="json") for call in res.trace]}
    if brief is not None and enriched:
        from types import SimpleNamespace
        from core.citations import audit

        actx = ctx.agent_ctx()
        ctx.news_state["citations"] = audit(SimpleNamespace(sources=brief.links, key_points=brief.bullets, reasoning=""),
                                             actx.evidence_for("news_researcher"),
                                             ctx.agent_executor("news_researcher").results)
    await ctx.events.emit("news_state", **ctx.news_state)
    if brief is not None:
        await ctx.events.emit("news_brief", bullets=brief.bullets, links=brief.links)


# --- analysts --------------------------------------------------------------------------------------------------------

async def _with_timeout(coro, agent: str, timeout: float) -> AgentReport:
    try:
        return await asyncio.wait_for(coro, timeout)
    except asyncio.TimeoutError:
        return AgentReport(agent=agent, error=f"timeout after {timeout:.0f}s")


async def analysts(ctx, params: dict) -> None:
    active = ctx.active_agents()
    managed = getattr(ctx.llm, "before_call", None) is not None
    max_turns = LS.local_int("LOCAL_MAX_TURNS") if ctx.local else params.get("max_turns")
    timeout = LS.local_float("LOCAL_TIMEOUT_S") if ctx.local else float(params.get("timeout_s", 60))
    # local: one GPU → agents take turns; each agent's timeout starts when it gets the GPU, not while queued
    slots = asyncio.Semaphore(max(1, LS.local_int("LOCAL_CONCURRENCY"))) if ctx.local else None
    actx = ctx.agent_ctx()
    for aid in active:                                          # injected features (generic, D4 extension point)
        p = ctx.registry.get("agent", aid)
        ids = p.manifest.features_for(ctx.asset_type)
        if ids:
            actx.features[aid] = await ctx.features.for_agent(ids)

    async def run_agent(aid: str) -> AgentReport:
        p = ctx.registry.get("agent", aid)
        a = Analyst(p, ctx.llm, ctx.models["analyst"], ctx.agent_executor(aid), max_turns=max_turns,
                    enable_search=ctx.search_mode == "grounded", thinking=LS.thinking("analyst"),
                    registry=ctx.registry)
        await ctx.events.emit("agent_started", agent=aid)
        r = await a.run(actx) if managed else await _with_timeout(a.run(actx), aid, timeout)
        ctx.prompt_ids[aid] = a.prompt_id
        if r.ok:
            await ctx.events.emit("agent_done", agent=aid, report=r.model_dump(mode="json"))
            for f in r.flags:
                await ctx.events.emit("check_flag", agent=aid, flag=f)
        else:
            await ctx.events.emit("agent_failed", agent=aid,
                                  reason="timeout" if (r.error or "").startswith("timeout") else "error", detail=r.error)
        await ctx.cost_update()
        return r

    async def one(aid: str) -> AgentReport:
        if slots is None:
            return await run_agent(aid)
        async with slots:
            return await run_agent(aid)

    ctx.reports = [await one(a) for a in active] if managed else list(await asyncio.gather(*(one(a) for a in active)))
    if not ctx.ok_reports:
        reasons = "; ".join(f"{r.agent}: {r.error}" for r in ctx.reports) or "no active analysts"
        raise RequiredStageFailed(f"no analyst returned a report ({reasons})"[:400])
    for aid in active:
        p = ctx.registry.get("agent", aid)
        ctx.used_plugins.append((p, None))
        for cid in p.manifest.checks:
            c = ctx.registry.get("check", cid)
            if c is not None:
                ctx.used_plugins.append((c, None))


# --- aggregate / debate / judge ----------------------------------------------------------------------------------

async def aggregate(ctx, params: dict) -> None:
    p = ctx.registry.get("aggregator", params["algorithm"])
    out = p.module.compute(AlgoInputs(reports=ctx.reports, context={"weights": ctx.weights}), p.manifest.default_params())
    ctx.s_raw = float(out.score)
    ctx.used_plugins.append((p, None))
    await ctx.events.emit("aggregate", s_raw=ctx.s_raw, weights=ctx.weights, present=[r.agent for r in ctx.ok_reports])


async def debate(ctx, params: dict) -> None:
    if not ctx.ok_reports:
        return
    ctx.debate, _ = await run_debate(ctx.llm, ctx.models["judge"], ctx.agent_ctx(), ctx.reports, ctx.s_raw,
                                     params["turns"], LS.thinking(params.get("thinking", "debate")), ctx.registry,
                                     max_turns=params.get("max_turns", 1))
    for aid in dict.fromkeys(t["agent"] for t in params["turns"]):
        ctx.used_plugins.append((ctx.registry.get("agent", aid), None))
    await ctx.cost_update()


async def judge(ctx, params: dict) -> None:
    if ctx.ok_reports:
        p = ctx.registry.get("agent", "judge")
        actx = ctx.agent_ctx()
        ids = p.manifest.features_for(ctx.asset_type)
        if ids:
            actx.features["judge"] = await ctx.features.for_agent(ids, reports=ctx.reports)
        j = Judge(p, ctx.llm, ctx.models["judge"], thinking=p.manifest.thinking or LS.thinking("judge"),
                  max_adjustment=params["max_adjustment"], max_turns=params.get("max_turns", 1), registry=ctx.registry)
        ctx.verdict, res = await j.run(actx, ctx.reports, ctx.debate, ctx.s_raw)
        ctx.used_plugins.append((p, None))
        if ctx.verdict is None:
            raise RequiredStageFailed(f"the judge returned no verdict ({res.error or 'no output'})"[:400])
    adj = ctx.verdict.adjustment if ctx.verdict else 0.0
    ctx.s_final = max(-1.0, min(1.0, ctx.s_raw + adj))
    if ctx.verdict:
        ctx.confidence = ctx.verdict.final_confidence
    elif ctx.ok_reports:
        ctx.confidence = sum(r.confidence for r in ctx.ok_reports) / len(ctx.ok_reports)
    else:
        ctx.confidence = 0.0
    await ctx.events.emit("judge", verdict=ctx.verdict.model_dump(mode="json") if ctx.verdict else None,
                          s_raw=ctx.s_raw, s_final=ctx.s_final, confidence=ctx.confidence)


# --- forecast ------------------------------------------------------------------------------------------------------

async def forecast(ctx, params: dict) -> None:
    if ctx.seed is None:
        ctx.seed = secrets.randbelow(2 ** 31)                  # seed_policy per_run: drawn here, stored with the run
    f = ctx.settings.forecast
    interval = ctx.settings.horizons[ctx.mode][ctx.horizon].interval
    base_ctx = {"price_now": ctx.price_now, "sigma_per_step": ctx.sigma, "steps": ctx.steps, "s_final": ctx.s_final,
                "step_label": interval, "mode": ctx.mode, "close": ctx.bars["Close"].to_numpy(dtype=float)}
    ids = [params["primary"], *params.get("baselines", [])]
    if "quant_only" in ids:
        bundle = ctx.registry.get("source", "get_indicators").module
        feats = bundle.feature_outputs(ctx.bars.tail(ctx.settings.point_in_time.indicator_bars), interval, ctx.registry)
        base_ctx["signals"] = feats["signal_labels"]
        ctx.indicator_features = feats
    for fid in ids:
        p = ctx.registry.get("forecaster", fid)
        if p is None or not p.enabled:
            raise ValueError(f"forecaster {fid!r} is not loaded")
        over = {"lambda": f.lambda_, "paths": f.mc_paths, "fan_points": f.fan_points, "seed": ctx.seed} \
            if fid == "monte_carlo_gbm" else ({"lambda": f.lambda_} if fid in ("analytic_gbm", "quant_only") else {})
        prm = {k: v for k, v in {**p.manifest.default_params(), **over}.items()
               if k in (p.manifest.params_schema.get("properties") or {})}
        out = p.module.compute(AlgoInputs(context=base_ctx), prm)
        ctx.forecasts[fid] = (out.forecast, fid == params["primary"], p.manifest.version, out.values)
        ctx.used_plugins.append((p, {k: v for k, v in prm.items() if k != "seed"} or None))
    primary = ctx.forecasts[params["primary"]][0]
    now = ctx.as_of or ctx.started_at
    ctx.target_time = now + timedelta(minutes=ctx.settings.horizons[ctx.mode][ctx.horizon].minutes)
    await ctx.events.emit("forecast", price_now=primary.price_now, p10=primary.p10, p50=primary.p50, p90=primary.p90,
                          prob_up=primary.prob_up, fan=primary.fan, steps=primary.steps, step_label=primary.step_label,
                          sigma_per_step=primary.sigma_per_step,
                          target_time=ctx.target_time.astimezone(timezone.utc).isoformat(timespec="seconds"),
                          baselines={k: {"p10": v[0].p10, "p50": v[0].p50, "p90": v[0].p90, "prob_up": v[0].prob_up}
                                     for k, v in ctx.forecasts.items() if not v[1]})


async def record(ctx, params: dict) -> None:
    from core.record import save_run

    if ctx.save:
        save_run(ctx)


BUILTIN: dict[str, Stage] = {
    "resolve_asset": resolve_asset, "budget_check": budget_check, "price_and_sigma": price_and_sigma,
    "data_quality": data_quality, "news": news, "analysts": analysts, "aggregate": aggregate, "debate": debate,
    "judge": judge, "forecast": forecast, "record": record,
}

