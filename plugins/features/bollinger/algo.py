"""Bollinger bands, ported unchanged from Funny Oracle mcp_server/indicators.py::bollinger."""
from __future__ import annotations

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def bollinger(close: pd.Series, period: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = close.rolling(period).mean()
    sd = close.rolling(period).std(ddof=0)
    upper, lower = mid + k * sd, mid - k * sd
    pct_b = (close - lower) / (upper - lower)
    return pd.DataFrame({"mid": mid, "upper": upper, "lower": lower, "pct_b": pct_b})


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars(inputs.context.get("interval", "1d"))["Close"]
    bb = bollinger(close, params["period"], params["k"]).iloc[-1]
    return AlgoOutput(values={k: float(bb[k]) for k in ("upper", "mid", "lower", "pct_b")})
