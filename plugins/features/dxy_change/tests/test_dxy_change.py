from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


@pytest.mark.parametrize("chg,label", [(1.5, "stronger"), (0.3, "flat"), (-1.0, "weaker"), (None, "n/a")])
def test_labels(chg, label):
    v = algo.compute(AlgoInputs(payloads={"get_macro": {"DXY": {"value": 104.2, "chg_1m_pct": chg}}}), {"flat_pct": 1.0})
    assert v.values["dollar_trend"] == label
