from pathlib import Path

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_flags_short_reports_only():
    short = AgentReport(agent="a", key_points=["▲ x"])
    full = AgentReport(agent="b", key_points=["▲ x", "▼ y", "• z"])
    assert algo.compute(AlgoInputs(reports=[short]), {"min_points": 3}).flags == ["too_few_key_points"]
    assert algo.compute(AlgoInputs(reports=[full]), {"min_points": 3}).flags == []
