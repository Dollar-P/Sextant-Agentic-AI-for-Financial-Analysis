"""MACD, ported unchanged from Funny Oracle mcp_server/indicators.py::macd."""
from __future__ import annotations

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    sig = line.ewm(span=signal, adjust=False).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    close = inputs.bars(inputs.context.get("interval", "1d"))["Close"]
    m = macd(close, params["fast"], params["slow"], params["signal"])
    last = m.iloc[-1]
    return AlgoOutput(values={"line": float(last["macd"]), "signal": float(last["signal"]), "hist": float(last["hist"]),
                              "hist_recent": [float(x) for x in m["hist"].dropna().tail(params["recent"])]})
