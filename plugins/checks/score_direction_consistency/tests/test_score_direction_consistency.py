from pathlib import Path

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"min_tagged": 2}


def flags(score, points):
    return algo.compute(AlgoInputs(reports=[AgentReport(agent="a", score=score, key_points=points)]), P).flags


def test_planted_inconsistent_report_is_flagged():
    # the LOCAL_LLM.md case: +0.7 with three bearish key points
    assert flags(0.7, ["▼ RSI 27 oversold", "▼ below SMA200", "▼ MACD bearish"]) == ["score_contradicts_key_points"]
    assert flags(-0.4, ["▲ a", "▲ b", "▼ c"]) == ["score_contradicts_key_points"]


def test_consistent_or_undecidable_reports_pass():
    assert flags(0.5, ["▲ a", "▲ b", "▼ c"]) == []
    assert flags(0.5, ["▲ a", "▼ b"]) == []                      # tie
    assert flags(0.5, ["• a", "▼ b"]) == []                      # fewer than 2 tagged
    assert flags(0.0, ["▼ a", "▼ b"]) == []                      # no direction claimed
    assert flags(0.5, ["RSI 55", "SMA50 above"]) == []           # untagged (v1 prompts)
