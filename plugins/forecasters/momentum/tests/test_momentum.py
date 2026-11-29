import math
from pathlib import Path

import numpy as np
import pytest

from core.config import load_settings
from core.contracts import AlgoInputs
from core.registry import default_registry, import_plugin_file
from core.stats import phi

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = default_registry().get("forecaster", "momentum").manifest.default_params()


def ctx(close, mode="swing", steps=21):
    return {"price_now": float(close[-1]), "sigma_per_step": 0.02, "steps": steps, "mode": mode, "close": close}


def test_params_equal_the_preregistered_settings():
    b = load_settings().baselines
    assert (P["tilt"], P["confidence"], P["lookback"]) == (b.tilt, b.confidence, b.momentum_lookback)


def test_up_trend_tilts_up_by_a_quarter_horizon_sigma():
    close = np.linspace(100, 130, 100)
    out = algo.compute(AlgoInputs(context=ctx(close)), P)
    f, v = out.forecast, out.values
    sh = 0.02 * math.sqrt(21)
    assert v["direction"] == 1 and v["lookback_bars"] == 63 and v["confidence"] == 0.6
    assert f.p50 == pytest.approx(130 * math.exp(0.25 * sh))
    assert f.prob_up == pytest.approx(phi(0.25))                # = 0.5987, independent of σ


def test_scalp_uses_the_horizon_length_and_short_history_has_no_tilt():
    close = np.array([10.0] * 10 + [9.0] * 6)                    # 15-step horizon: close[-16] = 10 → down
    out = algo.compute(AlgoInputs(context=ctx(close, "scalp", 15)), P)
    assert out.values["lookback_bars"] == 15 and out.values["direction"] == -1 and out.forecast.prob_up < 0.5
    short = algo.compute(AlgoInputs(context=ctx(close[:15], "scalp", 15)), P)
    assert short.values == {**short.values, "direction": 0, "reason": "insufficient_history"}
    assert short.forecast.prob_up == 0.5
