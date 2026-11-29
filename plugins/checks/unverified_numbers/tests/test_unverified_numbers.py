import json
from pathlib import Path

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"rel_tol": 0.005, "ignore_below": 10}
TOOLS = [json.dumps({"as_of": "2026-11-27T00:00:00+00:00", "data": {"rsi14": 27.93, "last": 91250.4,
                                                                    "pct_vs_sma": {"sma200": -12.47}}})]


def run(points, reasoning=""):
    rep = AgentReport(agent="technical", score=-0.3, confidence=0.6, key_points=points, reasoning=reasoning)
    return algo.compute(AlgoInputs(reports=[rep], context={"tool_texts": TOOLS}), P)


def test_numbers_from_tools_pass_at_cited_precision():
    out = run(["▼ RSI14 27.9 oversold", "▼ price 91,250 is 12.5% below SMA200", "• 3 tools used in 2026"])
    assert out.flags == [] and out.values["unverified"] == []


def test_planted_invented_number_is_flagged():
    out = run(["▼ RSI14 27.9", "▼ analyst target 140 implies downside"], "P/E of 63.2 is stretched")
    assert out.flags == ["unverified_numbers"] and out.values["unverified"] == ["140", "63.2"]
