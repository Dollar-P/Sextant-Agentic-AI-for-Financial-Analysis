"""random_walk baseline (new code, MIGRATION D1): zero-drift log-normal band from the run's σ."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput, Forecast
from core.stats import lognormal_band


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    band = lognormal_band(float(c["price_now"]), float(c["sigma_per_step"]), int(c["steps"]), 0.0)
    return AlgoOutput(forecast=Forecast(**band, step_label=c.get("step_label", "1d")), values={"direction": 0})
