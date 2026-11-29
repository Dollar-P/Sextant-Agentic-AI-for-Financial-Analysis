"""quant_only: Funny Oracle's QuantOnly without the Signal Engine. label_score (ported unchanged; weights are a
param) → s → analytic GBM forecast (same closed form as evaluation/baselines.py::analytic_forecast)."""
from __future__ import annotations

import math

from core.contracts import AlgoInputs, AlgoOutput, Forecast
from core.stats import lognormal_band

LABEL_SCORES = {
    "sma_regime": ({"golden_cross_regime": 1, "death_cross_regime": -1}, 0.30),
    "trend_vs_sma200": ({"above": 1, "below": -1}, 0.20),
    "trend_vs_sma50": ({"above": 1, "below": -1}, 0.20),
    "macd_momentum": ({"bullish_strengthening": 1, "bullish_fading": 0.5, "bearish_fading": -0.5,
                       "bearish_strengthening": -1}, 0.20),
    "rsi_zone": ({"bullish": 0.5, "bearish": -0.5, "overbought": -0.5, "oversold": 0.5}, 0.10),
}


def label_score(signals: dict, table: dict | None = None) -> float:
    table = table or LABEL_SCORES
    s = 0.0
    for key, (vals, w) in table.items():
        s += w * vals.get(signals.get(key), 0)
    return max(-1.0, min(1.0, s))


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    table = {k: (v["values"], v["weight"]) for k, v in params["label_scores"].items()}
    s = label_score(c["signals"], table)
    sigma, steps = float(c["sigma_per_step"]), int(c["steps"])
    sh = sigma * math.sqrt(steps)
    mu = max(-1.0, min(1.0, s)) * params["lambda"] * sh          # same order of operations as analytic_forecast
    fc = Forecast(**lognormal_band(float(c["price_now"]), sigma, steps, mu), step_label=c.get("step_label", "1d"))
    return AlgoOutput(forecast=fc, score=s, values={"score": s, "confidence": params["confidence"]})
