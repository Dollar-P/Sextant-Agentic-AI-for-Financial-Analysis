"""ATR, ported unchanged from Funny Oracle mcp_server/indicators.py::atr."""
from __future__ import annotations

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev = df["Close"].shift()
    tr = pd.concat(
        [df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    df = inputs.bars(inputs.context.get("interval", "1d"))
    a = atr(df, params["period"])
    last = float(df["Close"].iloc[-1])
    pct = a / df["Close"] * 100
    return AlgoOutput(values={"atr14": float(a.iloc[-1]), "atr_pct": float(a.iloc[-1] / last * 100),
                              "atr_pct_recent": [float(x) for x in pct.dropna().tail(params["recent"])]})
