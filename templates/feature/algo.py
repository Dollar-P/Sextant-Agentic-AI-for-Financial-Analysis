"""Template feature plugin: pure and deterministic. No network, no LLM, no global state."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars("1d")["Close"]
    value = float(close.iloc[-1] / close.rolling(params["period"]).mean().iloc[-1] - 1) * 100
    near = params["near_pct"]
    label = "above" if value > near else "below" if value < -near else "near"
    return AlgoOutput(values={"my_value": rnum(value, 2), "my_label": label})
