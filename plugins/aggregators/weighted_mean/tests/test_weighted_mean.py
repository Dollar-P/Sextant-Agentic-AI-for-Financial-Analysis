"""Ported from Funny Oracle tests/test_montecarlo.py::test_weighted_score_renormalizes (assertions unchanged)."""
from pathlib import Path

import pytest

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
weighted_score = algo.weighted_score


def test_weighted_score_renormalizes():
    w = {"a": 0.5, "b": 0.5, "c": 0.0}
    assert weighted_score({"a": (1.0, 1.0), "b": (-1.0, 1.0)}, w) == 0
    assert weighted_score({"a": (1.0, 1.0)}, w) == 1.0           # b absent → renormalized
    assert weighted_score({"a": (1.0, 0.2), "b": (-1.0, 0.8)}, w) == pytest.approx(-0.6)
    assert weighted_score({"c": (1.0, 1.0)}, w) == 0.0            # zero weight only
    assert weighted_score({}, w) == 0.0


def test_compute_drops_failed_agents():
    reps = [AgentReport(agent="a", score=1.0, confidence=0.2), AgentReport(agent="b", score=-1.0, confidence=0.8),
            AgentReport(agent="c", score=1.0, confidence=1.0, error="timeout")]
    out = algo.compute(AlgoInputs(reports=reps, context={"weights": {"a": 0.5, "b": 0.5, "c": 0.5}}), {})
    assert out.score == pytest.approx(-0.6) and out.values["present"] == ["a", "b"]
