from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"discount_rate": 0.09, "cheap_yield_pct": 5.0, "expensive_yield_pct": 2.0}


def run(fcf, mc):
    return algo.compute(AlgoInputs(payloads={"get_fundamentals": {"free_cash_flow": fcf, "market_cap": mc}}), P).values


def test_by_hand():
    # FCF 3, MC 100 → yield 3 %; g = (0.09·100 − 3)/(100 + 3) = 6/103 = 5.825 %; check: 3·1.05825/(0.09 − 0.05825) = 100
    v = run(3.0, 100.0)
    assert v == {"fcf_yield_pct": 3.0, "implied_growth_pct": pytest.approx(5.83, abs=0.01), "label": "fair"}
    assert 3.0 * (1 + 6 / 103) / (0.09 - 6 / 103) == pytest.approx(100.0)
    assert run(6.0, 100.0)["label"] == "cheap" and run(1.0, 100.0)["label"] == "expensive"
    assert run(-2.0, 100.0)["label"] == "negative_fcf" and run(None, 100.0)["label"] == "n/a"
