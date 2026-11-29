"""momentum baseline (new code, MIGRATION D1).

direction = sign(close[-1] / close[-1 - L] − 1), with L = 63 bars (swing) or the horizon length in bars (scalp);
median log return = direction · tilt · σ_horizon, with tilt = 0.25 (a fraction of horizon σ) and fixed confidence
0.6. Too little history, or a zero return, gives no tilt (direction 0). Funny Oracle's Momentum was a trading
strategy, so no code is ported.
"""
from __future__ import annotations

import math

import numpy as np

from core.contracts import AlgoInputs, AlgoOutput, Forecast
from core.stats import lognormal_band


def lookback_for(mode: str, steps: int, lookback: dict) -> int:
    v = lookback[mode]
    return int(steps) if v == "horizon_steps" else int(v)


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    close = np.asarray(c["close"], dtype=float)
    sigma, steps = float(c["sigma_per_step"]), int(c["steps"])
    L = lookback_for(c.get("mode", "swing"), steps, params["lookback"])
    reason = None
    if len(close) <= L:
        direction, reason = 0, "insufficient_history"
    else:
        r = close[-1] / close[-1 - L] - 1
        direction = int(np.sign(r))
    mu = direction * params["tilt"] * sigma * math.sqrt(steps)
    fc = Forecast(**lognormal_band(float(c["price_now"]), sigma, steps, mu), step_label=c.get("step_label", "1d"))
    return AlgoOutput(forecast=fc, values={"direction": direction, "lookback_bars": L,
                                           "confidence": params["confidence"], "reason": reason})
