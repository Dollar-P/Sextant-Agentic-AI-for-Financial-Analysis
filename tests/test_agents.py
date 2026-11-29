"""core/agents.py: prompts, injected features, method cards, checks, news researcher, debate, judge.

Ported from Funny Oracle tests/test_llm.py (agent-level tests: prompt rendering, news researcher modes, grounding
through an agent) and tests/pro/test_p1_foundation.py (prompt identity), adapted to YAML agents."""
from __future__ import annotations

import hashlib
import json

import anyio
import pytest

from core.agents import (Analyst, AgentContext, Judge, NewsResearcher, apply_checks, clip_words, load_template,
                         method_context, render, run_debate)
from core.contracts import AgentReport, MethodCard
from core.llm import LLM
from core.registry import default_registry, split_front_matter
from core import ROOT
from tests.fakes import AGENT_JSON, VERDICT, FakeExecutor, FakeGemini, fn_call_response, text_response

MODEL = "gemini-3.5-flash-lite"
REG = default_registry()

# sha256[:16] of Funny Oracle agents/prompts/v2/*.md (read-only, 2026-11-28). The v1 bodies must be byte-identical.
OLD_V2 = {"analyst": "a6f576baef10187f", "news_researcher": "4386ce6973a1caff", "bull": "4d254b89d308725a",
          "bear": "2f99ab8bb3c81b00", "bull_reply": "778a4d27210a973b", "judge": "636b8e8f044af986"}
OLD_FOCUS = {"business": "c7db9550668da968", "technical": "e7bcedd12ce16514", "valuation": "b30de8b987e7a32e",
             "macro": "2f6e3621597d510b", "psychology": "583d9a588cda416a"}


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def ctx(asset="crypto", **kw):
    return AgentContext(ticker="BTC-USD", asset_type=asset, mode="swing", horizon="1M", interval="1d", **kw)


@pytest.mark.parametrize("name", sorted(OLD_V2))
def test_v1_templates_are_byte_identical_to_funny_oracle_v2(name):
    assert _h(load_template(f"{name}@v1")) == OLD_V2[name]


@pytest.mark.parametrize("agent", sorted(OLD_FOCUS))
def test_v1_focus_files_are_byte_identical_to_funny_oracle_v2(agent):
    text = (ROOT / "plugins" / "agents" / agent / "focus" / "v1.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert _h(split_front_matter(text)[1]) == OLD_FOCUS[agent]


def test_rendered_v1_system_prompt_equals_the_old_construction():
    """Funny Oracle BaseAgent.system_prompt: render(_analyst, role=…, focus=focus_for(…), context=…, search_rule=…)."""
    import copy

    p = copy.copy(REG.get("agent", "macro"))                      # the v1 configuration of the agent
    p.manifest = p.manifest.model_copy(update={"template": "analyst@v1", "focus": "v1"})
    a = Analyst(p, LLM("mock"), "mock", FakeExecutor(), enable_search=True)
    c = ctx("gold")
    focus = (ROOT / "plugins/agents/macro/focus/v1.md").read_text("utf-8").split("## gold\n", 1)[1].strip()
    expected = render(load_template("analyst@v1"), role="macro", ticker="BTC-USD", asset_type="gold", mode="swing",
                      horizon="1M", now=c.now, focus=focus, max_turns=8, context="",
                      search_rule=" or Google Search results")
    assert a.system_prompt(c) == expected
    assert "Real yields and the dollar are the MOST important drivers for gold" in expected
    assert a.user_prompt(c) == 'Analyze BTC-USD for the next 1M (swing mode).\nSuggested price interval for this horizon: "1d".'


def test_prompt_rendering_has_no_placeholders():
    for p in REG.plugins["agent"].values():
        if p.manifest.output != "report":
            continue
        for asset in ("stock", "crypto", "gold"):
            a = Analyst(p, LLM("mock"), MODEL, FakeExecutor(), enable_search=True)
            sp = a.system_prompt(ctx(asset))
            assert "{" not in sp.split("JSON")[0], (p.id, asset)
            assert a.tool_names(ctx(asset)), (p.id, asset)


def test_tool_maps_copied_exactly_from_funny_oracle():
    t = {p.id: p.manifest.tools for p in REG.plugins["agent"].values() if p.manifest.output == "report"}
    assert t["business"] == {"stock": ["get_fundamentals", "get_news"], "*": ["get_news"]}
    assert t["technical"] == {"*": ["get_price_history", "get_indicators"]}
    assert t["valuation"] == {"stock": ["get_fundamentals", "get_price_history", "get_indicators"],
                              "crypto": ["get_onchain_lite", "get_indicators", "get_price_history"],
                              "gold": ["get_macro", "get_indicators", "get_price_history"]}
    assert t["macro"] == {"*": ["get_macro", "get_news"]}
    assert t["psychology"] == {"*": ["get_sentiment", "get_news", "get_price_history"]}
    flags = {p.id: (p.manifest.uses_search, p.manifest.uses_news_brief) for p in REG.plugins["agent"].values()
             if p.manifest.output == "report"}
    assert flags == {"business": (True, True), "technical": (False, False), "valuation": (False, False),
                     "macro": (True, True), "psychology": (True, True)}


def test_agent_run_with_gemini_fake(fresh_db):
    fake = FakeGemini([fn_call_response(("get_indicators", {"ticker": "BTC-USD"})), text_response(AGENT_JSON)])
    a = Analyst(REG.get("agent", "technical"), LLM("gemini", client=fake), MODEL, FakeExecutor())
    rep = anyio.run(a.run, ctx())
    assert rep.ok and rep.score == 0.4 and rep.model == MODEL and rep.prompt_id == "analyst@v2+technical/focus@v2"
    assert "senior technical analyst" in fake.requests[0]["config"].system_instruction


def test_grounding_sources_through_an_agent(fresh_db):
    fake = FakeGemini([text_response(AGENT_JSON, grounding=["https://a.example", "https://b.example"])])
    a = Analyst(REG.get("agent", "macro"), LLM("gemini", client=fake), MODEL, FakeExecutor(), enable_search=True)
    rep = anyio.run(a.run, ctx())
    assert any("https://a.example" in s for s in rep.sources) and rep.trace[0].tool == "google_search"


def test_news_researcher_search_mode(fresh_db):
    brief = json.dumps({"bullets": ["Fed holds rates (2026-11-18)"], "links": []})
    fake = FakeGemini([text_response(brief, grounding=["https://news.example/a"])])
    nr = NewsResearcher(REG.get("agent", "news_researcher"), LLM("gemini", client=fake), MODEL, None, "search")
    nb, res = anyio.run(nr.run, ctx())
    assert res.error is None and nb.bullets and "https://news.example/a" in nb.links
    cfg = fake.requests[0]["config"]
    assert any(t.google_search for t in cfg.tools) and not any(t.function_declarations for t in cfg.tools)


def test_news_researcher_tool_mode(fresh_db):
    brief = json.dumps({"bullets": ["Headline A"], "links": ["https://x"]})
    fake = FakeGemini([fn_call_response(("get_news", {"ticker": "BTC-USD"})), text_response(brief)])
    ex = FakeExecutor()
    nr = NewsResearcher(REG.get("agent", "news_researcher"), LLM("gemini", client=fake), MODEL, ex, "tool")
    nb, _ = anyio.run(nr.run, ctx())
    assert nb.bullets == ["Headline A"] and ex.calls[0][0] == "get_news"
    assert not any(t.google_search for t in fake.requests[0]["config"].tools)


def test_judge_clamps_and_debate_clips(fresh_db):
    v = {**VERDICT, "adjustment": 0.9}
    j = Judge(REG.get("agent", "judge"), LLM("gemini", client=FakeGemini([text_response(json.dumps(v))])), MODEL)
    verdict, _ = anyio.run(lambda: j.run(ctx(), [], [], 0.1))
    assert verdict.adjustment == pytest.approx(0.2)
    assert clip_words("a b c d", 2) == "a b …"
    long = json.dumps({"argument": "word " * 200, "strongest_opponent_point": "p"})
    fake = FakeGemini([text_response(long)])
    turns, _ = anyio.run(lambda: run_debate(LLM("gemini", client=fake), MODEL, ctx(), [], 0.1,
                                            [{"agent": "bull", "prompt": "bull_reply", "turn": "reply", "words": 80}],
                                            "low"))
    assert len(turns[0].argument.split()) <= 81
    assert "You are the BULL giving the final" in fake.requests[0]["config"].system_instruction


def test_injected_features_are_listed_with_units_in_the_user_prompt():
    a = Analyst(REG.get("agent", "valuation"), LLM("mock"), "mock", FakeExecutor())
    c = ctx("stock", features={"valuation": {"pct_to_target": {"pct_to_target_mean": 25.0, "n_analysts": 40}}})
    up = a.user_prompt(c)
    assert "Pre-computed features" in up and "- pct_to_target.pct_to_target_mean = 25.0 % — % from price" in up
    assert "- pct_to_target.n_analysts = 40 — number of analyst opinions" in up


def test_method_cards_are_injected_only_where_they_apply(tmp_path):
    from core.registry import Registry

    reg = Registry()
    reg.methods["m1"] = MethodCard(id="m1", version="1.0.0", name="M", description="d", applies_to_agents=["valuation"],
                                   asset_types=["stock"], required_features=[], body="Step 1. Do X.\n")
    reg.methods["needs_off"] = MethodCard(id="needs_off", version="1.0.0", name="N", description="d",
                                          applies_to_agents=["valuation"], asset_types=["stock"],
                                          required_features=["not_loaded"], body="Never shown.\n")
    assert method_context("valuation", "stock", ["m1", "needs_off"], reg) == "\nApply these analysis methods:\nStep 1. Do X.\n"
    assert method_context("valuation", "gold", ["m1"], reg) == ""
    assert method_context("technical", "stock", ["m1"], reg) == ""


def test_checks_flag_a_planted_inconsistent_report():
    rep = AgentReport(agent="technical", score=0.7, confidence=0.6,
                      key_points=["▼ RSI 27.9 oversold", "▼ 91,250 below SMA200", "▼ MACD 3.1 bearish"])
    out = apply_checks(rep, ["score_direction_consistency", "unverified_numbers"], REG,
                       {"tool_texts": [json.dumps({"data": {"rsi14": 27.93, "last": 91250.4}})]})
    assert out.flags == ["score_contradicts_key_points", "unverified_numbers"]   # 3.1 is in no tool result
    assert out.confidence == 0.6                                              # on_fail: flag (no change)


def test_numbers_from_the_shared_news_brief_are_verified(fresh_db):
    """P4 finding 2b: a number quoted from the news brief is not 'unverified'."""
    from core.contracts import NewsBrief
    from tests.fakes import AGENT

    out = {**AGENT, "key_points": ["▲ ETF inflows of 570 million this week", "• b", "• c"], "reasoning": "r"}
    fake = FakeGemini([text_response(json.dumps(out))])
    a = Analyst(REG.get("agent", "macro"), LLM("gemini", client=fake), MODEL, FakeExecutor())
    with_brief = anyio.run(a.run, ctx(news=NewsBrief(bullets=["BTC ETFs took in 570 million (2026-11-25)"])))
    assert "unverified_numbers" not in with_brief.flags
    fake2 = FakeGemini([text_response(json.dumps(out))])
    a2 = Analyst(REG.get("agent", "macro"), LLM("gemini", client=fake2), MODEL, FakeExecutor())
    without = anyio.run(a2.run, ctx())
    assert "unverified_numbers" in without.flags
