"""Run events from the pipeline, with the role-aware fake Gemini.

Ported from Funny Oracle tests/test_events.py (assertions unchanged except: `quant` → `forecast`; stage names are
the pipeline stage types; run_done carries run_id / experiment_id instead of prediction_id). EventSink unit tests
are in tests/core/test_core_misc.py; the budget-estimate and provider tests in tests/test_cost.py /
tests/core/test_config.py; model overrides in tests/test_pipeline.py.
"""
from __future__ import annotations

import asyncio

import anyio
import pytest

from core import cost
from core.cost import BudgetExceeded, BudgetGuard
from core.events import EVENT_TYPES
from core.llm import LLM
from core.pipeline import run_pipeline
from tests.fakes import FakeExecutor
from tests.role_fake import RoleFake, synthetic_prices  # noqa: F401  (fixture)

AGENTS = ["business", "technical", "valuation", "macro", "psychology"]
SWING_STAGES = ["price_and_sigma", "data_quality", "news", "analysts", "aggregate", "debate", "judge", "forecast",
                "record", "done"]


def run_with_events(fake=None, ticker="NVDA", mode="swing", horizon="1M", llm=None, **kw):
    events: list[dict] = []

    async def on_event(ev):
        events.append(ev)

    llm = llm or LLM("gemini", client=fake or RoleFake())
    ctx = anyio.run(lambda: run_pipeline(f"{mode}_default", ticker, horizon, llm=llm, executor=FakeExecutor(), seed=7,
                                         on_event=on_event, **kw))
    return ctx, events


def types_of(events):
    return [e["type"] for e in events]


def test_swing_event_order(fresh_db, synthetic_prices):
    p, ev = run_with_events()
    t = types_of(ev)
    assert set(t) <= set(EVENT_TYPES)
    assert all(e["run_id"] == p.run_id for e in ev)
    assert [e["seq"] for e in ev] == list(range(1, len(ev) + 1))
    assert all(isinstance(e["ts"], int) for e in ev)
    assert t[0] == "run_started" and t[-1] == "run_done"
    assert ev[0]["agents"] == AGENTS and ev[0]["models"]["analyst"] == p.models["analyst"]
    assert [e["name"] for e in ev if e["type"] == "stage"] == SWING_STAGES
    i_analysts = next(i for i, e in enumerate(ev) if e["type"] == "stage" and e["name"] == "analysts")
    i_aggregate = next(i for i, e in enumerate(ev) if e["type"] == "stage" and e["name"] == "aggregate")
    for a in AGENTS:
        mine = [(i, e["type"]) for i, e in enumerate(ev) if e.get("agent") == a and e["type"] != "check_flag"]
        kinds = [k for _, k in mine]
        assert kinds[0] == "agent_started" and kinds[-1] == "agent_done", (a, kinds)
        assert kinds.index("tool_call") < kinds.index("tool_result") < kinds.index("agent_done")
        assert all(i_analysts < i < i_aggregate for i, _ in mine)
    done = [e for e in ev if e["type"] == "agent_done"]
    assert {e["report"]["agent"] for e in done} == set(AGENTS)
    order = [k for k in t if k in ("aggregate", "debate_turn", "judge", "forecast", "run_done")]
    assert order == ["aggregate", "debate_turn", "debate_turn", "debate_turn", "judge", "forecast", "run_done"]
    turns = [e for e in ev if e["type"] == "debate_turn"]
    assert [(e["side"], e["turn"]) for e in turns] == [("bull", 1), ("bear", 2), ("bull", 3)]
    assert turns[0]["responding_to"] is None and turns[1]["responding_to"]
    agg = next(e for e in ev if e["type"] == "aggregate")
    assert agg["s_raw"] == pytest.approx(p.s_raw)
    j = next(e for e in ev if e["type"] == "judge")
    assert j["verdict"]["headline"] == "Bulls win by a whisker" and j["s_final"] == pytest.approx(p.s_final)
    q = next(e for e in ev if e["type"] == "forecast")
    primary = p.forecasts["monte_carlo_gbm"][0]
    assert q["p50"] == pytest.approx(primary.p50) and q["fan"]["p50"]
    assert set(q["baselines"]) == {"random_walk", "momentum", "sma_trend", "quant_only"}
    final = ev[-1]
    assert final["run_id"] == p.run_id and final["experiment_id"] == p.experiment_id
    cu = [e for e in ev if e["type"] == "cost_update"]
    assert len(cu) == 5 + 2 and cu[-1]["run_cost_thb"] == pytest.approx(cost.usd_to_thb(cost.run_cost(p.run_id)))


def test_scalp_has_no_news_or_debate_stage(fresh_db, synthetic_prices):
    _, ev = run_with_events(ticker="BTC-USD", mode="scalp", horizon="15m")
    stages = [e["name"] for e in ev if e["type"] == "stage"]
    assert stages == ["price_and_sigma", "data_quality", "analysts", "aggregate", "judge", "forecast", "record", "done"]
    assert "debate_turn" not in types_of(ev)


def test_failed_agent_emits_agent_failed(fresh_db, synthetic_prices):
    _, ev = run_with_events(RoleFake(fail_agents={"valuation"}))
    f = [e for e in ev if e["type"] == "agent_failed"]
    assert [e["agent"] for e in f] == ["valuation"] and f[0]["reason"] == "error"


def test_timeout_reason(fresh_db, synthetic_prices, monkeypatch):
    from core.agents import Analyst

    orig = Analyst.run

    async def slow(self, ctx):
        if self.name == "technical":
            await asyncio.sleep(30)
        return await orig(self, ctx)

    monkeypatch.setattr(Analyst, "run", slow)
    from core.config import load_pipelines

    pipe = load_pipelines()["swing_default"]
    pipe.stage("analysts").params["timeout_s"] = 1.0
    ev: list[dict] = []

    async def on_event(e):
        ev.append(e)

    anyio.run(lambda: run_pipeline(pipe, "NVDA", "1M", llm=LLM("gemini", client=RoleFake()), executor=FakeExecutor(),
                                   seed=7, on_event=on_event))
    f = next(e for e in ev if e["type"] == "agent_failed" and e["agent"] == "technical")
    assert f["reason"] == "timeout"


def test_news_researcher_events(fresh_db, synthetic_prices):
    _, ev = run_with_events(RoleFake(search_ok=False))
    nb = [e for e in ev if e["type"] == "news_brief"]
    assert nb and nb[0]["bullets"] == ["News A"]
    i_news = next(i for i, e in enumerate(ev) if e.get("name") == "news")
    i_an = next(i for i, e in enumerate(ev) if e.get("name") == "analysts")
    assert i_news < ev.index(nb[0]) < i_an


def test_no_callback_means_no_change(fresh_db, synthetic_prices):
    p = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", llm=LLM("gemini", client=RoleFake()),
                                       executor=FakeExecutor(), seed=7))
    assert p.experiment_id is not None and p.verdict is not None and len(p.debate) == 3


def test_broken_callback_never_breaks_the_run(fresh_db, synthetic_prices):
    async def boom(ev):
        raise RuntimeError("subscriber died")

    p = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", llm=LLM("gemini", client=RoleFake()),
                                       executor=FakeExecutor(), seed=7, on_event=boom))
    assert p.experiment_id is not None


def test_budget_refusal_emits_fatal_error(fresh_db, synthetic_prices):
    events = []

    async def on_event(ev):
        events.append(ev)

    llm = LLM("gemini", client=RoleFake(), guard=BudgetGuard(budget_thb=0.0))
    with pytest.raises(BudgetExceeded):
        anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", llm=llm, executor=FakeExecutor(),
                                       on_event=on_event, run_id="fixed"))
    assert types_of(events) == ["error"] and events[0]["fatal"] and events[0]["kind"] == "budget"
    assert events[0]["run_id"] == "fixed"


def test_grounded_search_emits_search_events(fresh_db):
    from core.agents import AgentContext, Analyst
    from core.events import EventSink
    from core.registry import default_registry
    from tests.fakes import AGENT_JSON, FakeGemini, text_response

    got = []

    async def cb(e):
        got.append(e)

    llm = LLM("gemini", client=FakeGemini([text_response(AGENT_JSON, grounding=["https://a", "https://b"])]))
    llm.events = EventSink(cb, "r")
    ctx = AgentContext(ticker="NVDA", asset_type="stock", mode="swing", horizon="1M", interval="1d")
    a = Analyst(default_registry().get("agent", "macro"), llm, "gemini-3.5-flash-lite", FakeExecutor(),
                enable_search=True)
    anyio.run(a.run, ctx)
    assert [(e["type"], e["agent"]) for e in got if e["type"] == "search"] == [("search", "macro"), ("search", "macro")]
    catalog = next(e for e in got if e["type"] == "agent_tools")
    assert catalog["user_bytes"] > 0
