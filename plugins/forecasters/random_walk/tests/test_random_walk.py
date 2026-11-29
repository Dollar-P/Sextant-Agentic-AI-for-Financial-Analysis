import math
from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_no_tilt_by_hand():
    f = algo.compute(AlgoInputs(context={"price_now": 50.0, "sigma_per_step": 0.01, "steps": 16}), {}).forecast
    assert f.p50 == 50.0 and f.prob_up == 0.5
    assert f.p90 == pytest.approx(50 * math.exp(1.2815515655446004 * 0.04))
