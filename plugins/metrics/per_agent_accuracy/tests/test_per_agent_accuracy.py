from pathlib import Path

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    rows = [{"price_now": 100, "actual_price": 110, "reports": [{"agent": "macro", "score": 0.3},
                                                                {"agent": "technical", "score": -0.2},
                                                                {"agent": "valuation", "score": 0.0},
                                                                {"agent": "business", "score": 0.5, "error": "timeout"}]},
            {"price_now": 100, "actual_price": 90, "reports": [{"agent": "macro", "score": -0.1}]}]
    v = algo.compute(AlgoInputs(forecasts=rows), {}).values["agents"]
    assert set(v) == {"macro", "technical"}                     # score 0 and failed reports excluded
    assert v["macro"]["value"] == 1.0 and v["macro"]["n"] == 2 and v["technical"]["value"] == 0.0
