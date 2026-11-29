"""RSI, ported unchanged from Funny Oracle mcp_server/indicators.py::rsi."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0)


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars(inputs.context.get("interval", "1d"))["Close"]
    return AlgoOutput(values={"rsi": float(rsi(close, params["period"]).iloc[-1])})
