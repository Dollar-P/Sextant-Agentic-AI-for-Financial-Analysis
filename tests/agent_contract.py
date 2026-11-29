"""Generic agent contract used by every plugins/agents/<id>/tests: the manifest loads, prompts render with no unknown
variables, and a mock run returns a valid output for stock, crypto and gold (recorded fixtures, no model)."""
from __future__ import annotations

import re

import anyio

from core.agents import Analyst, AgentContext, Judge, NewsResearcher, run_debate
from core.contracts import AgentReport, DebateArgument
from core.llm import LLM
from core.registry import default_registry
from core.tools import SourceExecutor

TICKERS = {"stock": "NVDA", "crypto": "BTC-USD", "gold": "GC=F"}
PLACEHOLDER = re.compile(r"\{[a-z_]+\}")


def ctx(asset: str) -> AgentContext:
    return AgentContext(ticker=TICKERS[asset], asset_type=asset, mode="swing", horizon="1M", interval="1d",
                        extra_vars={"horizon_end": "2026-12-28", "since_date": "2026-11-14"})   # set by RunContext


def reports() -> list[AgentReport]:
    return [AgentReport(agent="technical", score=0.3, confidence=0.7, key_points=["▲ a", "▲ b", "• c"],
                        reasoning="r"), AgentReport(agent="macro", score=-0.1, confidence=0.5, key_points=["▼ x"])]


def check_agent(agent_id: str) -> None:
    reg = default_registry()
    p = reg.get("agent", agent_id)
    assert p is not None, [r.reason for r in reg.rejected if r.id == agent_id]
    m = p.manifest
    llm = LLM("mock", run_id=f"contract-{agent_id}")
    for asset in ("stock", "crypto", "gold"):
        c = ctx(asset)
        ex = SourceExecutor(run_id=f"contract-{agent_id}-{asset}")
        if m.output == "report":
            a = Analyst(p, llm, "mock", ex)
            sp = a.system_prompt(c)
            assert not PLACEHOLDER.search(sp), (agent_id, asset, PLACEHOLDER.findall(sp))
            assert a.tool_names(c), (agent_id, asset)
            rep = anyio.run(a.run, c)
            assert rep.ok, rep.error
            assert rep.agent == agent_id and rep.model == "mock" and rep.agent_version == m.version
            assert -1 <= rep.score <= 1 and 0 <= rep.confidence <= 1 and rep.scenario_probs is not None
            assert rep.trace and all(t.error is None for t in rep.trace)
            assert "score_contradicts_key_points" not in rep.flags and "unverified_numbers" not in rep.flags
        elif m.output == "news_brief":
            nr = NewsResearcher(p, llm, "mock", ex, "tool")
            assert not PLACEHOLDER.search(nr.system_prompt(c))
            brief, res = anyio.run(nr.run, c)
            assert brief is not None and brief.bullets and res.trace[0].tool == "get_news"
        elif m.output == "debate":
            prompt = "bull" if agent_id == "bull" else "bear"
            turns, _ = anyio.run(lambda: run_debate(llm, "mock", c, reports(), 0.12,
                                                    [{"agent": agent_id, "prompt": prompt, "turn": "opening",
                                                      "words": 150}], "low"))
            assert len(turns) == 1 and isinstance(turns[0], DebateArgument)
        elif m.output == "verdict":
            j = Judge(p, llm, "mock")
            assert not PLACEHOLDER.search(j.system_prompt(c, 0.1))
            v, res = anyio.run(lambda: j.run(c, reports(), [], 0.1))
            assert v is not None and -0.2 <= v.adjustment <= 0.2 and res.error is None
