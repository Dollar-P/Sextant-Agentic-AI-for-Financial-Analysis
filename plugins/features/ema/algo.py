"""EMA12/26 as computed in Funny Oracle mcp_server/indicators.py::compute_all (fixed spans: layout names)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput

SPANS = (12, 26)


def series(close):
    return {p: close.ewm(span=p, adjust=False).mean() for p in SPANS}


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars(inputs.context.get("interval", "1d"))["Close"]
    return AlgoOutput(values={f"ema{p}": float(values.iloc[-1]) for p, values in series(close).items()})
