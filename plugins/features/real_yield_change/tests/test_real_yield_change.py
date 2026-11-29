from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


@pytest.mark.parametrize("chg,label", [(0.25, "rising"), (0.10, "rising"), (0.05, "flat"), (-0.1, "falling"), (None, "n/a")])
def test_labels(chg, label):
    v = algo.compute(AlgoInputs(payloads={"get_macro": {"DFII10": {"value": 1.9, "chg_1m": chg}}}), {"flat_pp": 0.10})
    assert v.values["real_yield_trend"] == label


def test_on_the_recorded_macro_payload(call):
    d = call("get_macro")["data"]
    v = algo.compute(AlgoInputs(payloads={"get_macro": d}), {"flat_pp": 0.10}).values
    assert v["dfii10"] == d["DFII10"]["value"] and v["real_yield_trend"] in ("rising", "flat", "falling")
