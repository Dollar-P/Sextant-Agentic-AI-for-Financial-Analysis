"""Pure calculations on one completed OHLCV series."""
from __future__ import annotations

from math import isfinite

import numpy as np

import pandas as pd

from core.contracts import AlgoInputs, AlgoOutput


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    bars = inputs.bars("1d").sort_index()
    c, high, low, volume = (bars[k] for k in ("Close", "High", "Low", "Volume"))
    returns = c.pct_change(fill_method=None)
    values = {}

    def put(key, value):
        if pd.notna(value) and isfinite(value):
            values[key] = round(float(value), 5)

    for n in (1, 5, 20, 63):
        if len(c) > n:
            put(f"return_{n}_pct", 100 * (c.iloc[-1] / c.iloc[-n - 1] - 1))
    if len(c) >= 20:
        put("trend_vs_sma20_pct", 100 * (c.iloc[-1] / c.tail(20).mean() - 1))
        put("drawdown_20_pct", 100 * (c.iloc[-1] / c.tail(20).max() - 1))
    if len(returns) > 20:
        put("realized_vol_20_daily_pct", returns.tail(20).std() * 100)
    if len(volume) > 20:
        prior = volume.iloc[-21:-1]
        if prior.notna().all() and prior.mean() > 0:
            put("relative_volume_20", volume.iloc[-1] / prior.mean())
    if len(c) >= 20 and volume.tail(20).notna().all() and volume.tail(20).sum() > 0:
        typical = (high + low + c) / 3
        put("typical_price_vwap_proxy_20", (typical * volume).tail(20).sum() / volume.tail(20).sum())
        direction = c.diff().tail(20)
        put("obv_change_19", (volume.tail(19) * np.sign(direction.iloc[-19:])).sum())
    if len(c) >= 28:
        up, down = high.diff(), -low.diff()
        positive = up.where((up > down) & (up > 0), 0)
        negative = down.where((down > up) & (down > 0), 0)
        true_range = pd.concat([(high - low), (high - c.shift()).abs(), (low - c.shift()).abs()], axis=1).max(axis=1)
        alpha = 1 / 14
        pdi = positive.ewm(alpha=alpha, adjust=False, min_periods=14).mean()
        ndi = negative.ewm(alpha=alpha, adjust=False, min_periods=14).mean()
        dx = (pdi - ndi).abs().div((pdi + ndi).where(true_range.ewm(alpha=alpha).mean() > 0))
        put("adx14_ewm", 100 * dx.ewm(alpha=alpha, adjust=False, min_periods=14).mean().iloc[-1])
    return AlgoOutput(values=values)
