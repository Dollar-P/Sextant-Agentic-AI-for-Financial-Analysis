from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import default_registry, import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
PARAMS = default_registry().get("forecaster", "quant_only").manifest.default_params()


def test_label_score_ported_value():
    # Funny Oracle tests/pro/test_p5_backtest.py::test_analytic_forecast_matches_monte_carlo (label part)
    assert algo.label_score({"sma_regime": "golden_cross_regime", "trend_vs_sma200": "above", "trend_vs_sma50": "above",
                             "macd_momentum": "bullish_strengthening", "rsi_zone": "bullish"}) == pytest.approx(0.95)


def test_param_table_equals_the_old_constant():
    table = {k: (v["values"], v["weight"]) for k, v in PARAMS["label_scores"].items()}
    assert table == algo.LABEL_SCORES and PARAMS["confidence"] == 0.6


def test_forecast_equals_analytic_gbm_with_the_label_score():
    analytic = default_registry().get("forecaster", "analytic_gbm").module.analytic_forecast
    sig = {"sma_regime": "death_cross_regime", "trend_vs_sma200": "below", "rsi_zone": "oversold"}
    out = algo.compute(AlgoInputs(context={"price_now": 200.0, "sigma_per_step": 0.015, "steps": 21, "signals": sig}),
                       PARAMS)
    assert out.score == pytest.approx(-0.3 - 0.2 + 0.05)
    assert out.forecast.model_dump() == analytic(200.0, 0.015, 21, out.score).model_dump()
