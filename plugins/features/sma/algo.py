"""SMA20/50/200 and % distance, as computed in Funny Oracle mcp_server/indicators.py::compute_all.
Periods are fixed: the compute_all_v1 layout names them (sma20, sma50, sma200)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput

PERIODS = (20, 50, 200)


def series(close):
    return {p: close.rolling(p).mean() for p in PERIODS}


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars(inputs.context.get("interval", "1d"))["Close"]
    last = float(close.iloc[-1])
    sma = {p: values.iloc[-1] if len(close) >= p else None for p, values in series(close).items()}
    values: dict = {f"sma{p}": (None if v is None else float(v)) for p, v in sma.items()}
    for p, v in sma.items():
        values[f"pct_vs_sma{p}"] = float((last / v - 1) * 100) if v else None
    return AlgoOutput(values=values)
