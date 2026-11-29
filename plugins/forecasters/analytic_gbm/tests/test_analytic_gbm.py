"""Ported from Funny Oracle tests/pro/test_p5_backtest.py::test_analytic_forecast_matches_monte_carlo."""
import math
from pathlib import Path

import pytest

from core.registry import default_registry, import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_analytic_forecast_matches_monte_carlo():
    simulate = default_registry().get("forecaster", "monte_carlo_gbm").module.simulate
    a = algo.analytic_forecast(100.0, 0.02, 21, 0.6)
    m = simulate(100.0, 0.02, 21, 0.6, seed=1, paths=200_000)
    for k in ("p10", "p50", "p90", "prob_up"):
        assert getattr(a, k) == pytest.approx(getattr(m, k), rel=5e-3), k


def test_by_hand():
    # σ_h = 0.02·√25 = 0.1; S = 1, λ = 0.5 → μ = 0.05; P(up) = Φ(0.5)
    f = algo.analytic_forecast(100.0, 0.02, 25, 1.0)
    assert f.p50 == pytest.approx(100 * math.exp(0.05)) and f.prob_up == pytest.approx(0.6914624612740131)
    assert f.p90 == pytest.approx(100 * math.exp(0.05 + 1.2815515655446004 * 0.1))
    assert algo.analytic_forecast(100.0, 0.02, 25, 7.0).p50 == f.p50          # S clipped to ±1
