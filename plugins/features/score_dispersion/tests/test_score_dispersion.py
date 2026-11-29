from pathlib import Path

from core.contracts import AgentReport, AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"split_range": 0.6}


def reps(*scores, failed=()):
    return [AgentReport(agent=f"a{i}", score=s) for i, s in enumerate(scores)] + \
           [AgentReport(agent="x", score=s, error="timeout") for s in failed]


def test_by_hand():
    v = algo.compute(AlgoInputs(reports=reps(0.5, -0.3, 0.1, failed=(0.9,))), P).values
    assert v == {"score_std": 0.327, "score_range": 0.8,   # pstdev(0.5,-0.3,0.1) = sqrt(0.32/3)
                 "n_bullish": 2, "n_bearish": 1, "agreement": "split"}
    assert algo.compute(AlgoInputs(reports=reps(0.2, -0.1)), P).values["agreement"] == "mixed"
    assert algo.compute(AlgoInputs(reports=reps(0.2, 0.0, 0.4)), P).values["agreement"] == "agree"
    assert algo.compute(AlgoInputs(reports=reps(failed=(0.5,))), P).values["agreement"] == "n/a"
