"""Deterministic signal labels, ported from Funny Oracle mcp_server/indicators.py (label_* functions).

The label functions are unchanged; their thresholds are now keyword parameters, and their defaults are the old
constants. `compute()` reproduces the `signals` block of `compute_all`, key for key and in the same order.
"""
from __future__ import annotations

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def _missing(x) -> bool:
    return x is None or pd.isna(x)


def label_bollinger(pct_b, upper=1.0, near_upper=0.8, near_lower=0.2, lower=0.0) -> str:
    """%B: 0 = lower band, 1 = upper band."""
    if _missing(pct_b):
        return "n/a"
    if pct_b > upper:
        return "above_upper_band"
    if pct_b >= near_upper:
        return "near_upper_band"
    if pct_b > near_lower:
        return "mid_band"
    if pct_b >= lower:
        return "near_lower_band"
    return "below_lower_band"


def label_rsi(v, overbought=70, bullish=55, neutral_low=45, oversold=30) -> str:
    if _missing(v):
        return "n/a"
    if v >= overbought:
        return "overbought"
    if v >= bullish:
        return "bullish"
    if v > neutral_low:
        return "neutral"
    if v > oversold:
        return "bearish"
    return "oversold"


def label_macd(hist: pd.Series, lookback: int = 3) -> dict:
    """macd_cross within the last `lookback` bars + momentum of the histogram."""
    h = pd.Series(hist).dropna()
    out = {"macd_cross": "none", "macd_cross_bars_ago": None, "macd_momentum": "n/a"}
    if len(h) < 2:
        return out
    for ago in range(0, min(lookback, len(h) - 1)):
        cur, prev = h.iloc[-1 - ago], h.iloc[-2 - ago]
        if prev <= 0 < cur:
            out.update(macd_cross="bullish_cross", macd_cross_bars_ago=ago)
            break
        if prev >= 0 > cur:
            out.update(macd_cross="bearish_cross", macd_cross_bars_ago=ago)
            break
    cur, prev = h.iloc[-1], h.iloc[-2]
    if cur > 0:
        out["macd_momentum"] = "bullish_strengthening" if cur > prev else "bullish_fading"
    elif cur < 0:
        out["macd_momentum"] = "bearish_strengthening" if cur < prev else "bearish_fading"
    else:
        out["macd_momentum"] = "flat"
    return out


def label_vs(price: float, ma) -> str:
    if _missing(ma):
        return "n/a"
    return "above" if price > ma else "below" if price < ma else "at"


def label_regime(sma50, sma200) -> str:
    if _missing(sma50) or _missing(sma200):
        return "n/a"
    return "golden_cross_regime" if sma50 > sma200 else "death_cross_regime"


def label_volume(z, very_high=2, high=1, low=-1) -> str:
    if _missing(z):
        return "n/a"
    if z >= very_high:
        return "very_high"
    if z >= high:
        return "high"
    if z <= low:
        return "low"
    return "normal"


def label_volatility(atr_pct: pd.Series, window: int = 100, min_points: int = 20, elevated: float = 1.3,
                     compressed: float = 0.75) -> str:
    s = pd.Series(atr_pct).dropna().tail(window)
    if len(s) < min_points:
        return "n/a"
    ratio = s.iloc[-1] / s.median()
    return "elevated" if ratio > elevated else "compressed" if ratio < compressed else "normal"


def labels(last: float, f: dict, params: dict) -> dict:
    """The compute_all `signals` block from feature outputs `f` (keyed by feature id)."""
    sma = f["sma"]
    return {
        "price_vs_bollinger": label_bollinger(f["bollinger"]["pct_b"], **params["bollinger"]),
        "rsi_zone": label_rsi(f["rsi"]["rsi"], **params["rsi"]),
        **label_macd(pd.Series(f["macd"]["hist_recent"], dtype=float), params["macd_cross_lookback"]),
        "trend_vs_sma20": label_vs(last, sma["sma20"]),
        "trend_vs_sma50": label_vs(last, sma["sma50"]),
        "trend_vs_sma200": label_vs(last, sma["sma200"]),
        "sma_regime": label_regime(sma["sma50"], sma["sma200"]),
        "volume_state": label_volume(f["volume_zscore"]["volume_z20"], **params["volume"]),
        "volatility_state": label_volatility(pd.Series(f["atr"]["atr_pct_recent"], dtype=float), **params["volatility"]),
    }


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    return AlgoOutput(values=labels(float(c["last"]), c["features"], params))
