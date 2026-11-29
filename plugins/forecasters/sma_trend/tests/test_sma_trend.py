import math
from pathlib import Path

import numpy as np
import pytest

from core.config import load_settings
from core.contracts import AlgoInputs
from core.registry import default_registry, import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = default_registry().get("forecaster", "sma_trend").manifest.default_params()


def test_params_equal_the_preregistered_settings():
    b = load_settings().baselines
    assert (P["tilt"], P["confidence"], P["fast"], P["slow"]) == (b.tilt, b.confidence, b.sma_fast, b.sma_slow)


@pytest.mark.parametrize("closes,direction", [(np.linspace(100, 200, 250), 1), (np.linspace(200, 100, 250), -1),
                                              (np.full(250, 5.0), 0), (np.linspace(100, 200, 150), 0)])
def test_direction(closes, direction):
    out = algo.compute(AlgoInputs(context={"price_now": float(closes[-1]), "sigma_per_step": 0.01, "steps": 21,
                                           "close": closes}), P)
    assert out.values["direction"] == direction
    assert out.forecast.p50 == pytest.approx(closes[-1] * math.exp(direction * 0.25 * 0.01 * math.sqrt(21)))
