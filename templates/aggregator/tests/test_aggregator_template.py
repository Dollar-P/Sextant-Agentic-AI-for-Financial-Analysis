from pathlib import Path

import pytest

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_mean_drops_failed_agents():
    reps = [AgentReport(agent="a", score=0.5), AgentReport(agent="b", score=-0.1),
            AgentReport(agent="c", score=1.0, error="timeout")]
    assert algo.compute(AlgoInputs(reports=reps), {}).score == pytest.approx(0.2)
    assert algo.compute(AlgoInputs(reports=[]), {}).score == 0.0
