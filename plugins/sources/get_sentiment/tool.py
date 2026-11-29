"""get_sentiment: ported from Funny Oracle mcp_server/server.py (body unchanged; proxies are now a param)."""
from __future__ import annotations

import asyncio
from typing import Any

from core.asset import normalize
from core.contracts import Provenance, SourceResult


def _rsi():
    from core.registry import default_registry

    return default_registry().get("feature", "rsi").module.rsi


def sentiment(asset_type: str, ticker: str | None, proxies: dict, ds) -> dict:
    asset_type = asset_type.lower().strip()
    if asset_type not in proxies:
        raise ValueError("asset_type must be stock, crypto, or gold")
    sym = normalize(ticker) if ticker else proxies[asset_type]
    out: dict = {"asset_type": asset_type, "ticker": sym}

    df = ds.fetch_ohlcv(sym, "1d", "1y")
    c = df["Close"]
    hi52 = df["High"].max()
    out["dist_from_52w_high_pct"] = ds._num((c.iloc[-1] / hi52 - 1) * 100, 2)
    out["dist_from_52w_low_pct"] = ds._num((c.iloc[-1] / df["Low"].min() - 1) * 100, 2)
    out["ret_1m_pct"] = ds._num((c.iloc[-1] / c.iloc[max(0, len(c) - 22)] - 1) * 100, 2)
    out["ret_3m_pct"] = ds._num((c.iloc[-1] / c.iloc[max(0, len(c) - 64)] - 1) * 100, 2)
    sma50 = c.rolling(50).mean().iloc[-1]
    out["pct_vs_sma50"] = ds._num((c.iloc[-1] / sma50 - 1) * 100, 2)
    out["rsi14"] = ds._num(_rsi()(c).iloc[-1], 1)

    try:
        v = ds.fetch_ohlcv("^VIX", "1d", "3mo")["Close"]
        out["vix"] = ds._num(v.iloc[-1], 2)
        out["vix_3m_avg"] = ds._num(v.mean(), 2)
    except Exception as e:
        out["vix_error"] = str(e)[:100]

    if asset_type == "crypto":
        try:
            out["crypto_fear_greed"] = ds.fetch_fear_greed()
        except Exception as e:
            out["fear_greed_error"] = str(e)[:100]
    return out


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    prov = Provenance(source_id="yfinance+alternative.me", url="https://finance.yahoo.com/quote/%5EVIX/",
                      fetched_at=now, as_of=now, params=params, point_in_time=False)
    try:
        data = await asyncio.to_thread(sentiment, params["asset_type"], params.get("ticker"), params["proxies"],
                                       ctx.data)
        return SourceResult(data=data, provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
