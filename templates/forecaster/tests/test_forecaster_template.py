import math
from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_band_by_hand():
    out = algo.compute(AlgoInputs(context={"price_now": 100, "sigma_per_step": 0.01, "steps": 25}),
                       {"z": 1.2815515655446004})
    f = out.forecast
    assert f.p50 == 100 and f.prob_up == 0.5
    assert f.p90 == pytest.approx(100 * math.exp(1.2815515655446004 * 0.05))
    assert f.p10 * f.p90 == pytest.approx(100 ** 2)
