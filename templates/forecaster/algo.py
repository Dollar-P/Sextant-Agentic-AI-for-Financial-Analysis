"""Template forecaster: closed-form zero-drift band. Seed any randomness from params."""
from __future__ import annotations

import math

from core.contracts import AlgoInputs, AlgoOutput, Forecast


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    price, s, n = float(c["price_now"]), float(c["sigma_per_step"]), int(c["steps"])
    sh = s * math.sqrt(n)
    fc = Forecast(price_now=price, p10=price * math.exp(-params["z"] * sh), p50=price,
                  p90=price * math.exp(params["z"] * sh), prob_up=0.5, sigma_per_step=s, steps=n,
                  step_label=c.get("step_label", "1d"))
    return AlgoOutput(forecast=fc)
