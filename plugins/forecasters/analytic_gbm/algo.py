"""Closed form of monte_carlo_gbm, ported from Funny Oracle evaluation/baselines.py::analytic_forecast."""
from __future__ import annotations

import math

from core.contracts import AlgoInputs, AlgoOutput, Forecast
from core.stats import lognormal_band


def analytic_forecast(price: float, sigma_step: float, steps: int, s_final: float, lam: float = 0.5,
                      step_label: str = "1d") -> Forecast:
    """log return ~ N(S·λ·σ√T, σ√T)."""
    sh = sigma_step * math.sqrt(steps)
    mu = max(-1.0, min(1.0, s_final)) * lam * sh
    return Forecast(**lognormal_band(price, sigma_step, steps, mu), step_label=step_label)


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    fc = analytic_forecast(float(c["price_now"]), float(c["sigma_per_step"]), int(c["steps"]),
                           float(c.get("s_final", 0.0)), params["lambda"], c.get("step_label", "1d"))
    return AlgoOutput(forecast=fc)
