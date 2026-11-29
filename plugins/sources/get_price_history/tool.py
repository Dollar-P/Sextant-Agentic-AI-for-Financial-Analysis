"""get_price_history: ported from Funny Oracle mcp_server/server.py (get_price_history + price_history_payload).
The payload is unchanged. `price_history_payload` is shared with the point-in-time executor (P3)."""
from __future__ import annotations

import asyncio
from typing import Any

import numpy as np

from core.asset import classify, normalize
from core.contracts import Provenance, SourceResult


def price_history_payload(df, ticker: str, interval: str, period: str | None, ctx) -> dict:
    """get_price_history's response for a given DataFrame."""
    ds = ctx.data
    c = df["Close"]
    logret = np.log(c).diff().dropna()
    summary = {
        "ticker": normalize(ticker),
        "asset_type": classify(ticker),
        "interval": interval,
        "period": period or ds.default_period(interval),
        "first_bar": df.index[0].isoformat(),
        "last_bar": df.index[-1].isoformat(),
        "n_bars": len(df),
        "last": ds._num(c.iloc[-1]),
        "chg_pct_period": ds._num((c.iloc[-1] / c.iloc[0] - 1) * 100, 2),
        "chg_pct_last_bar": ds._num((c.iloc[-1] / c.iloc[-2] - 1) * 100, 2) if len(c) > 1 else None,
        "high": ds._num(df["High"].max()),
        "low": ds._num(df["Low"].min()),
        "stdev_logret_per_bar": ds._num(logret.std(), 5),
    }
    intraday = interval in ds.intraday_intervals()
    fmt = "%m-%d %H:%M" if intraday else "%Y-%m-%d"

    def bars(n):
        tail = df.tail(n)
        return [
            [ts.strftime(fmt), ds._num(r.Open), ds._num(r.High), ds._num(r.Low), ds._num(r.Close), int(r.Volume)]
            for ts, r in zip(tail.index, tail.itertuples())
        ]

    out = {"summary": summary, "bar_columns": ["t", "o", "h", "l", "c", "v"], "bars": bars(20)}
    n = 20
    while _size(out) > ctx.budget and n > 5:  # leave room for envelope
        n -= 2
        out["bars"] = bars(n)
    return out


def _size(obj) -> int:
    import json

    return len(json.dumps(obj, separators=(",", ":"), default=str))


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    t, iv, period = params["ticker"], params["interval"], params.get("period")
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{normalize(t)}/history",
                      fetched_at=now, params=params, point_in_time=True)
    try:
        df = await asyncio.to_thread(ctx.data.fetch_ohlcv, t, iv, period)
        prov.as_of = df.index[-1].to_pydatetime()
        return SourceResult(data=price_history_payload(df, t, iv, period, ctx), provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
