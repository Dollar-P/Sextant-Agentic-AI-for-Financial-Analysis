"""sma_trend baseline (new code, MIGRATION D1): direction = sign(mean of last 50 closes − mean of last 200),
the same comparison as Funny Oracle's SmaCross (which was a trading strategy); fewer than 200 bars → no tilt.
Median log return = direction · tilt · σ_horizon."""
from __future__ import annotations

import math

import numpy as np

from core.contracts import AlgoInputs, AlgoOutput, Forecast
from core.stats import lognormal_band


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    close = np.asarray(c["close"], dtype=float)
    sigma, steps = float(c["sigma_per_step"]), int(c["steps"])
    reason = None
    if len(close) < params["slow"]:
        direction, reason = 0, "insufficient_history"
    else:
        direction = int(np.sign(close[-params["fast"]:].mean() - close[-params["slow"]:].mean()))
    mu = direction * params["tilt"] * sigma * math.sqrt(steps)
    fc = Forecast(**lognormal_band(float(c["price_now"]), sigma, steps, mu), step_label=c.get("step_label", "1d"))
    return AlgoOutput(forecast=fc, values={"direction": direction, "confidence": params["confidence"], "reason": reason})
