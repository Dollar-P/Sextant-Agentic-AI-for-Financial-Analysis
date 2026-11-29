"""Support / resistance, ported unchanged from Funny Oracle mcp_server/indicators.py::support_resistance."""
from __future__ import annotations

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def support_resistance(df: pd.DataFrame, window: int = 5, lookback: int = 120, n: int = 3) -> dict:
    """Nearest swing-low supports below and swing-high resistances above the last close."""
    d = df.tail(lookback)
    last = float(d["Close"].iloc[-1])
    span = 2 * window + 1
    highs = d["High"][d["High"] == d["High"].rolling(span, center=True).max()].dropna()
    lows = d["Low"][d["Low"] == d["Low"].rolling(span, center=True).min()].dropna()
    res = sorted({float(x) for x in highs if x > last})[:n]
    sup = sorted({float(x) for x in lows if x < last}, reverse=True)[:n]
    # Fall back to range extremes so the LLM always gets something.
    if not res:
        res = [float(d["High"].max())]
    if not sup:
        sup = [float(d["Low"].min())]
    return {"support": sup, "resistance": res}


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    df = inputs.bars(inputs.context.get("interval", "1d"))
    lv = support_resistance(df, params["window"], params["lookback"], params["n"])
    last = float(df["Close"].iloc[-1])
    return AlgoOutput(values={**lv, "pct_to_nearest_support": (lv["support"][0] / last - 1) * 100,
                              "pct_to_nearest_resistance": (lv["resistance"][0] / last - 1) * 100})
