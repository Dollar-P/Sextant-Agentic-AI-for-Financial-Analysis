"""Ticker discovery, history, and typed analyst-facing data.

Bars come from core.data (the same shared fetchers the sources use). On GET routes the DB cache is read but never
written (core.store.readonly_scope)."""
from __future__ import annotations

import asyncio
import logging
import re

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

import core.data as data
from api.market_data import AssetData, Category, Source, data_mode, finite, missing_data, project, quote_link
from core.asset import CURATED, classify, normalize

log = logging.getLogger(__name__)
router = APIRouter()

PRESETS = ["NVDA", "AAPL", "BTC-USD", "ETH-USD", "GC=F"]
ALIASES = {"GOLD": "GC=F", "BITCOIN": "BTC-USD", "ETHEREUM": "ETH-USD"}


def _entry(sym: str, name: str, source: str = "curated") -> dict:
    return {"symbol": normalize(sym), "name": name, "asset_type": classify(sym), "source": source,
            "currency": None, "exchange": None, "coverage": "unverified"}


def remote_search(q: str, limit: int = 8) -> list[dict]:
    """yfinance search (equities, ETFs, crypto, futures)."""
    import yfinance as yf

    res = yf.Search(q, max_results=limit, news_count=0)
    out = []
    for it in res.quotes or []:
        sym, kind = it.get("symbol"), (it.get("quoteType") or "").upper()
        if isinstance(sym, str) and SYMBOL.fullmatch(normalize(sym)) and kind in {"EQUITY", "ETF", "CRYPTOCURRENCY", "FUTURE"}:
            out.append(_entry(sym, it.get("shortname") or it.get("longname") or sym, "yfinance"))
    return out


@router.get("/tickers/search")
async def search(q: str = Query("", max_length=100), remote: bool = True, limit: int = Query(10, ge=1, le=25)):
    mode = data_mode()
    status = "offline" if remote and mode == "fixture" else "not_requested"
    qn = q.strip().upper()
    if not qn:
        return {"results": [_entry(s, n) for s, n in CURATED if s in PRESETS][:limit], "presets": PRESETS,
                "data_mode": mode, "remote_status": status}
    qn = normalize(ALIASES.get(qn, qn))
    hits = [_entry(s, n) for s, n in CURATED if qn in s or qn.lower() in n.lower()]
    hits.sort(key=lambda h: (not h["symbol"].startswith(qn), h["symbol"]))
    if remote and mode == "live" and len(qn) >= 2 and len(hits) < limit:
        try:
            more = await asyncio.wait_for(asyncio.to_thread(remote_search, q.strip()), 4)
            status = "used"
        except Exception as exc:
            log.info("ticker lookup unavailable (%s)", type(exc).__name__)
            status = "unavailable"
            more = []
        seen = {h["symbol"] for h in hits}
        for result in more:
            if result["symbol"] not in seen:
                hits.append(result)
                seen.add(result["symbol"])
    return {"results": hits[:limit], "presets": PRESETS, "data_mode": mode, "remote_status": status,
            "normalized_query": qn if SYMBOL.fullmatch(qn) else None}


def _parse_ts(s: str | None) -> pd.Timestamp | None:
    if not s:
        return None
    s = s.strip()
    if len(s) > 19 and s[-6] == " ":  # an unencoded "+00:00" offset arrives as " 00:00"
        s = s[:-6] + "+" + s[-5:]
    t = pd.Timestamp(s)
    if pd.isna(t):
        raise ValueError("timestamp must be a date or ISO timestamp")
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


COARSER = ["1m", "5m", "15m", "1h", "1d"]
INTERVALS = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"}
SYMBOL = re.compile(r"[A-Z0-9^][A-Z0-9.^=_-]{0,31}")
PERIOD = re.compile(r"(?:[1-9]\d{0,2}(?:d|wk|mo|y)|max|ytd)")


def _symbol(ticker: str) -> str:
    symbol = normalize(ALIASES.get(ticker.strip().upper(), ticker))
    if not SYMBOL.fullmatch(symbol):
        raise HTTPException(422, "Enter a valid ticker symbol.")
    return symbol


def history_window(ticker: str, interval: str, start: pd.Timestamp, end: pd.Timestamp | None) -> tuple[str, pd.DataFrame]:
    """Bars covering [start, end]; falls back to a coarser interval when the requested one no longer reaches back."""
    chain = COARSER[COARSER.index(interval):] if interval in COARSER else [interval, "1d"]
    last: tuple[str, pd.DataFrame] | None = None
    errors: list[Exception] = []
    for iv in chain:
        try:
            df = data.fetch_ohlcv(ticker, iv, None).sort_index()
        except Exception as e:
            log.info("history %s %s failed (%s)", ticker, iv, type(e).__name__)
            errors.append(e)
            continue
        win = df[(df.index >= start) & ((df.index <= end) if end is not None else True)]
        if last is None or len(win) > 0:
            last = (iv, win)
        if len(df) and df.index[0] <= start and len(win) >= 2:
            return iv, win
    if last is None:
        raise next((err for err in errors if not missing_data(err)), errors[-1])
    return last


@router.get("/history/{ticker}")
def history(ticker: str, interval: str = "1d", period: str | None = None, limit: int = Query(300, ge=1, le=1000),
            start: str | None = None, end: str | None = None):
    """Latest `limit` bars, or with `start` the bars between start and end. `interval` = the one actually used."""
    symbol = _symbol(ticker)
    if interval not in INTERVALS or (period is not None and not PERIOD.fullmatch(period)):
        raise HTTPException(422, "Unsupported history interval or period.")
    try:
        since, until = _parse_ts(start), _parse_ts(end)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Use ISO dates or timestamps for the history window.") from None
    if since is not None and until is not None and since > until:
        raise HTTPException(422, "The history start must not be after its end.")
    result = {"symbol": symbol, "interval": interval, "requested_interval": interval, "candles": [], "provenance": None,
              "status": "ok", "data_mode": data_mode(), "price_adjustment": "adjusted", "currency": None, "exchange": None,
              "requested_range": {"period": period, "start": start, "end": end}, "actual_range": None}
    try:
        if since is not None:
            used, df = history_window(symbol, interval, since, until)
        else:
            used, df = interval, data.fetch_ohlcv(symbol, interval, period).sort_index()
            if until is not None:
                df = df[df.index <= until]
    except Exception as exc:
        log.info("history %s unavailable (%s)", symbol, type(exc).__name__)
        return {**result, "status": "no_data" if missing_data(exc) else "unavailable",
                "error": "No bars were supplied for this symbol and timeframe." if missing_data(exc) else "The price source is unavailable."}
    candles = []
    df = df[~df.index.duplicated(keep="last")].iloc[-limit:]
    for ts, row in df.iterrows():
        ohlc = {key.lower(): finite(row[key]) for key in ("Open", "High", "Low", "Close")}
        if not pd.isna(ts) and all(value is not None for value in ohlc.values()):
            candles.append({"time": int(ts.timestamp()), **ohlc, "volume": finite(row.Volume)})
    if not candles:
        return {**result, "interval": used, "status": "no_data", "error": "No usable bars in the requested window."}
    first = pd.to_datetime(candles[0]["time"], unit="s", utc=True).isoformat()
    last = pd.to_datetime(candles[-1]["time"], unit="s", utc=True).isoformat()
    return {**result, "interval": used, "candles": candles, "actual_range": {"start": first, "end": last},
            "provenance": {**Source(source_id="yfinance", url=quote_link(symbol, "history"), observed_at=last,
                                    served_at=data.now_iso()).model_dump(), "as_of": last}}


@router.get("/assets/{ticker}/workspace/{view}")
def workspace(ticker: str, view: str, feed: str = "yahoo", series: str | None = None, refresh: bool = False):
    from api.asset_workspace import project_workspace
    from core.data.macro import CATALOG

    if view not in {"overview", "technical", "fundamentals", "macro", "news"}:
        raise HTTPException(404, "Unknown workspace view.")
    if series is not None and series not in CATALOG:
        raise HTTPException(422, "Unknown economic series.")
    if feed not in {"yahoo", "alpaca", "stooq", "coinbase"}:
        raise HTTPException(422, "Unknown market feed.")
    return project_workspace(_symbol(ticker), view, feed, series, refresh=refresh)


@router.get("/assets/{ticker}/data/{category}", response_model=AssetData)
def asset_data(ticker: str, category: Category):
    return project(_symbol(ticker), category)
