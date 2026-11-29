from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_value_by_hand_and_min_n_label():
    rows = [{"p50": 110, "actual_price": 100}, {"p50": 95, "actual_price": 100}]   # 10 % and 5 %
    m = algo.compute(AlgoInputs(forecasts=rows), {"min_n": 30}).metric
    assert m["value"] == pytest.approx(7.5) and m["n"] == 2 and m["label"] == "insufficient data"
    assert algo.compute(AlgoInputs(forecasts=rows), {"min_n": 2}).metric["label"] == "ok"
