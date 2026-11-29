"""Ported from Funny Oracle tests/test_montecarlo.py (simulate tests; assertions unchanged) + same-seed goldens."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
simulate = algo.simulate
GOLDEN = json.loads((Path(__file__).parents[4] / "tests" / "fixtures" / "golden" / "simulate.json").read_text("utf-8"))


def test_neutral_score_is_coin_flip():
    f = simulate(100, 0.02, 21, 0.0, seed=1)
    assert f.prob_up == pytest.approx(0.5, abs=0.02)
    assert f.p50 == pytest.approx(100, rel=0.005)
    assert f.p10 < f.p50 < f.p90


def test_full_confidence_shifts_median_half_sigma():
    sigma, T = 0.02, 21
    f = simulate(100, sigma, T, 1.0, seed=2)
    expected = 100 * math.exp(0.5 * sigma * math.sqrt(T))
    assert f.p50 == pytest.approx(expected, rel=0.005)
    assert f.prob_up == pytest.approx(0.6915, abs=0.02)  # Φ(0.5)
    neg = simulate(100, sigma, T, -1.0, seed=2)
    assert neg.prob_up == pytest.approx(1 - 0.6915, abs=0.02)


def test_band_width_matches_sigma():
    sigma, T = 0.03, 30
    f = simulate(100, sigma, T, 0.0, seed=3)
    z = 1.2816
    assert f.p90 == pytest.approx(100 * math.exp(z * sigma * math.sqrt(T)), rel=0.02)
    assert f.p10 == pytest.approx(100 * math.exp(-z * sigma * math.sqrt(T)), rel=0.02)


def test_score_is_clipped_and_fan_shape():
    f = simulate(50, 0.01, 15, 5.0, seed=4, step_label="1m")
    g = simulate(50, 0.01, 15, 1.0, seed=4, step_label="1m")
    assert f.p50 == pytest.approx(g.p50)
    assert f.fan["step"][0] == 0 and f.fan["step"][-1] == 15
    assert len(f.fan["p10"]) == len(f.fan["step"])
    assert all(a <= b <= c for a, b, c in zip(f.fan["p10"], f.fan["p50"], f.fan["p90"]))


def test_invalid_inputs():
    with pytest.raises(ValueError):
        simulate(0, 0.01, 10, 0)
    with pytest.raises(ValueError):
        simulate(100, 0.0, 10, 0)


@pytest.mark.parametrize("case", GOLDEN["cases"], ids=lambda c: f"seed{c['args']['seed']}")
def test_same_seed_same_output_as_funny_oracle(case):
    a = case["args"]
    params = {"lambda": 0.5, "paths": 10_000, "fan_points": 100, "seed": a["seed"]}
    ctx = {"price_now": a["price_now"], "sigma_per_step": a["sigma"], "steps": a["steps"], "s_final": a["s_final"],
           "step_label": "1d"}
    out = algo.compute(AlgoInputs(context=ctx), params).forecast
    assert out.model_dump() == case["forecast"]                 # exact float equality, every fan point


def test_defaults_match_settings():
    import yaml

    from core.config import load_settings

    m = yaml.safe_load((Path(__file__).parents[1] / "plugin.yaml").read_text("utf-8"))["params_schema"]["properties"]
    f = load_settings().forecast
    assert (m["lambda"]["default"], m["paths"]["default"], m["fan_points"]["default"]) == (f.lambda_, f.mc_paths,
                                                                                           f.fan_points)
