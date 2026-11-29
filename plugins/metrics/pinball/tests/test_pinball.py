from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_pinball_ported():
    assert algo.pinball([10], [12], 0.1) == pytest.approx(0.2)
    assert algo.pinball([10], [8], 0.1) == pytest.approx(1.8)
    assert algo.pinball([10], [12], 0.9) == pytest.approx(1.8)


def test_return_units_by_hand():
    rows = [{"price_now": 100, "p10": 90, "p50": 100, "p90": 110, "actual_price": 120}]
    out = algo.compute(AlgoInputs(forecasts=rows), {})
    # actual return +0.20; p10 −0.10 → d = 0.30 → 0.1·0.30; p50 0 → 0.5·0.20; p90 +0.10 → 0.9·0.10
    assert out.values == pytest.approx({"p10": 0.03, "p50": 0.10, "p90": 0.09})
    assert out.metric["value"] == pytest.approx(0.22 / 3)
