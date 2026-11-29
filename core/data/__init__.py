"""Shared, cached fetchers used by source plugins: yfinance, FRED, alternative.me, CoinGecko.

Ported from Funny Oracle `mcp_server/data_sources.py`: the logic and the output fields are unchanged.
Changes:
- Every network call goes through `transport()`. The live `Transport` uses yfinance and httpx; tests install a
  fixture transport (`set_transport`), so no test touches the network.
- Settings come from `config/settings.yaml` (TTLs, default periods) instead of `config.py`.
- The HTTP User-Agent is a generic Sextant UA (MIGRATION §4 P2).
Functions here may raise; the source runner turns exceptions into error envelopes.
"""
from __future__ import annotations

import io
import logging
import math
import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

import pandas as pd

from core import store
from core.asset import CURATED, coingecko_id, normalize

log = logging.getLogger(__name__)

HTTP_TIMEOUT = 15.0
# Browser-style prefix: FRED's public CSV endpoint stalls for non-browser User-Agents (verified 2026-11-28).
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Sextant/0.1 (+research; educational)"}


@lru_cache(maxsize=1)
def _settings():
    from core.config import load_settings

    return load_settings()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def intraday_intervals() -> set[str]:
    return set(_settings().tools.intraday_intervals)


def default_period(interval: str) -> str | None:
    return _settings().tools.default_period.get(interval)


def ttl(kind: str) -> int:
    return _settings().tools.cache_ttl_s[kind]  # type: ignore[index]


def _ttl_for(interval: str) -> int:
    return ttl("intraday") if interval in intraday_intervals() else ttl("daily")


def _num(x, nd: int = 4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return round(x, 2) if abs(x) >= 1000 else round(x, nd)


# --- transport --------------------------------------------------------------------------------------------------

class Transport:
    """Live network access. Swapped for a fixture transport in tests (`set_transport`)."""

    name = "live"

    def yf_history(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        import yfinance as yf

        return yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)

    def yf_info(self, ticker: str) -> dict:
        import yfinance as yf

        return yf.Ticker(ticker).info or {}

    def yf_news(self, ticker: str) -> list:
        import yfinance as yf

        return yf.Ticker(ticker).news or []

    def http_get(self, url: str, params: dict | None = None) -> tuple[str, Any]:
        """GET → (text, parsed JSON or None)."""
        import httpx

        with httpx.Client(timeout=HTTP_TIMEOUT, headers=UA, follow_redirects=True) as client:
            r = client.get(url, params=params)
            r.raise_for_status()
            try:
                return r.text, r.json()
            except ValueError:
                return r.text, None

    def provider_get(self, url: str, params: dict, headers: dict, timeout: float) -> tuple[str, Any]:
        """Fixed provider endpoints. Never log request URLs or forward credentials on redirects."""
        import json
        from urllib.error import HTTPError, URLError
        from urllib.parse import urlencode
        from urllib.request import HTTPRedirectHandler, Request, build_opener

        from core.data.providers import ProviderError

        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        query = url + ("?" + urlencode(params) if params else "")
        req = Request(query, headers={**UA, **headers})
        try:
            with build_opener(NoRedirect).open(req, timeout=timeout) as response:
                raw = response.read(25_000_001)
                if len(raw) > 25_000_000:
                    raise ProviderError("response_too_large")
        except HTTPError as exc:
            code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 429: "rate_limited"}.get(
                exc.code, "provider_redirect" if 300 <= exc.code < 400 else
                "upstream" if exc.code >= 500 else "request_rejected")
            retry = exc.headers.get("Retry-After", "")
            delay = float(retry) if retry.isascii() and retry.isdigit() and len(retry) <= 8 else None
            raise ProviderError(code, delay) from None
        except (TimeoutError, URLError, OSError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            raise ProviderError("timeout" if isinstance(reason, TimeoutError) else "connection") from None
        text = raw.decode("utf-8-sig", errors="replace")
        try:
            return text, json.loads(text)
        except ValueError:
            return text, None

    def exchange_bars(self, symbol: str, interval: str, since: int, limit: int, timeout: float) -> list:
        from core.data.providers import ProviderError

        try:
            import ccxt
        except ImportError:
            raise ProviderError("optional_dependency_missing") from None
        try:
            exchange = ccxt.coinbase({"enableRateLimit": True, "timeout": int(timeout * 1000)})
            return exchange.fetch_ohlcv(symbol, interval, since, limit)
        except ccxt.RateLimitExceeded:
            raise ProviderError("rate_limited") from None
        except ccxt.RequestTimeout:
            raise ProviderError("timeout") from None
        except ccxt.BaseError:
            raise ProviderError("upstream") from None


_TRANSPORT: Transport = Transport()


def transport() -> Transport:
    return _TRANSPORT


def set_transport(t: Transport) -> Transport:
    """Install a transport; returns the previous one (tests restore it)."""
    global _TRANSPORT
    old, _TRANSPORT = _TRANSPORT, t
    return old


def cached(key: str, seconds: int, load):
    """Isolate recorded data from provider cache entries, including pre-isolation rows."""
    if transport().name != "live":
        return load()
    return store.cached(f"live:v1:{key}", seconds, load)


# --- price -------------------------------------------------------------------------------------------------------

def fetch_ohlcv(ticker: str, interval: str = "1d", period: str | None = None) -> pd.DataFrame:
    """OHLCV DataFrame from yfinance (cached as JSON records)."""
    ticker = normalize(ticker)
    period = period or default_period(interval) or "1y"
    key = f"ohlcv:{ticker}:{interval}:{period}"

    def load():
        df = transport().yf_history(ticker, period, interval)
        if df is None or df.empty:
            return {"error": f"no price data for {ticker} ({interval}, {period})"}
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        df.index = pd.to_datetime(df.index, utc=True)
        return {
            "index": [ts.isoformat() for ts in df.index],
            "data": df.round(6).values.tolist(),
        }

    raw = cached(key, _ttl_for(interval), load)
    if raw.get("error"):
        raise ValueError(raw["error"])
    return pd.DataFrame(
        raw["data"],
        index=pd.to_datetime(raw["index"], utc=True),
        columns=["Open", "High", "Low", "Close", "Volume"],
    )


# --- fundamentals ------------------------------------------------------------------------------------------------

FUNDAMENTAL_FIELDS = {
    "name": "shortName",
    "sector": "sector",
    "industry": "industry",
    "currency": "currency",
    "market_cap": "marketCap",
    "price": "currentPrice",
    "pe_trailing": "trailingPE",
    "pe_forward": "forwardPE",
    "peg": "trailingPegRatio",
    "price_to_book": "priceToBook",
    "price_to_sales": "priceToSalesTrailing12Months",
    "ev_to_ebitda": "enterpriseToEbitda",
    "gross_margin": "grossMargins",
    "operating_margin": "operatingMargins",
    "profit_margin": "profitMargins",
    "revenue_growth_yoy": "revenueGrowth",
    "earnings_growth_yoy": "earningsGrowth",
    "free_cash_flow": "freeCashflow",
    "debt_to_equity": "debtToEquity",
    "roe": "returnOnEquity",
    "dividend_yield": "dividendYield",
    "beta": "beta",
    "52w_high": "fiftyTwoWeekHigh",
    "52w_low": "fiftyTwoWeekLow",
    "analyst_target_mean": "targetMeanPrice",
    "analyst_target_low": "targetLowPrice",
    "analyst_target_high": "targetHighPrice",
    "analyst_recommendation": "recommendationKey",
    "num_analysts": "numberOfAnalystOpinions",
}
INFO_KEYS = sorted({*FUNDAMENTAL_FIELDS.values(), "pegRatio", "regularMarketPrice", "previousClose"})


def fetch_fundamentals(ticker: str) -> dict:
    ticker = normalize(ticker)

    def load():
        info = transport().yf_info(ticker) or {}
        if not info or len(info) < 3:
            return {"error": f"no fundamentals for {ticker}"}
        out = {}
        for k, src in FUNDAMENTAL_FIELDS.items():
            v = info.get(src)
            out[k] = v if isinstance(v, str) or v is None else _num(v)
        if out.get("peg") is None:
            out["peg"] = _num(info.get("pegRatio"))
        if out.get("price") is None:
            out["price"] = _num(info.get("regularMarketPrice") or info.get("previousClose"))
        return {k: v for k, v in out.items() if v is not None}

    res = cached(f"fund:{ticker}", ttl("slow"), load)
    if res.get("error"):
        raise ValueError(res["error"])
    return res


# --- news --------------------------------------------------------------------------------------------------------

_NEWS_NAMES = dict(CURATED)


def _issuer_match(ticker: str, title: str, article: dict, content: dict) -> bool:
    tags = (article.get("relatedTickers") or []) + (content.get("relatedTickers") or [])
    tags += ((content.get("finance") or {}).get("stockTickers") or [])
    symbols = [tag.get("symbol") if isinstance(tag, dict) else tag for tag in tags]
    if any(normalize(s) == ticker for s in symbols if isinstance(s, str)):
        return True
    # Short unmarked symbols can be ordinary words, so require the cashtag for those.
    symbol = re.escape(ticker if len(ticker) >= 3 else "$" + ticker)
    name = _NEWS_NAMES.get(ticker)
    return bool(re.search(rf"(?<!\w){symbol}(?!\w)", title)
                or (name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", title, re.IGNORECASE)))


def fetch_news(ticker: str, limit: int = 8) -> list[dict]:
    ticker = normalize(ticker)

    def load():
        items = transport().yf_news(ticker) or []
        out = []
        for it in items:
            c = it.get("content") or it  # yfinance >=0.2.5x nests under "content"
            title = c.get("title")
            if not title:
                continue
            provider = c.get("provider") or {}
            link = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or c.get("link")
            date = c.get("pubDate")
            if date is None and c.get("providerPublishTime"):
                date = datetime.fromtimestamp(c["providerPublishTime"], timezone.utc).isoformat()
            out.append({
                "headline": title,
                "publisher": (provider.get("displayName") if isinstance(provider, dict) else provider) or c.get("publisher"),
                "date": date,
                "link": link,
                "relevance": "issuer" if _issuer_match(ticker, title, it, c) else "market_context",
            })
        return {"items": sorted(out, key=lambda article: article["relevance"] != "issuer")}

    res = cached(f"news:v2:{ticker}", ttl("daily"), load)
    return res["items"][:limit]


# --- macro -------------------------------------------------------------------------------------------------------

FRED_SERIES = {
    "FEDFUNDS": "Fed funds rate (%)",
    "CPIAUCSL": "CPI index (for YoY)",
    "DGS10": "10Y Treasury yield (%)",
    "DFII10": "10Y real yield / TIPS (%)",
    "T10Y2Y": "10Y-2Y spread (pp)",
}
FRED_API = "https://api.stlouisfed.org/fred/series/observations"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fred_public_url(series_id: str) -> str:
    """Key-free page for provenance (never the API URL, which carries the key)."""
    return f"https://fred.stlouisfed.org/series/{series_id}"


def fetch_fred_series(series_id: str) -> pd.Series:
    """Observations for one FRED series. Uses the API if FRED_API_KEY is set, else the public CSV."""
    key = (os.environ.get("FRED_API_KEY") or "").strip() if transport().name == "live" else ""

    def load():
        if key:
            _, js = transport().provider_get(FRED_API, {"series_id": series_id, "api_key": key, "file_type": "json",
                                                        "sort_order": "desc", "limit": 30}, {}, HTTP_TIMEOUT)
            obs = [(o["date"], o["value"]) for o in js["observations"]]
        else:
            text, _ = transport().http_get(FRED_CSV, {"id": series_id})
            df = pd.read_csv(io.StringIO(text))
            obs = list(zip(df.iloc[-30:, 0].astype(str), df.iloc[-30:, 1].astype(str)))
        clean = []
        for d, v in obs:
            try:
                fv = float(v)
            except ValueError:  # FRED uses "." for missing
                continue
            if math.isfinite(fv):
                clean.append((d, fv))
        clean.sort()
        return {"obs": clean}

    res = cached(f"fred:{series_id}", ttl("slow"), load)
    d, v = zip(*res["obs"]) if res["obs"] else ((), ())
    return pd.Series(v, index=pd.to_datetime(list(d)), name=series_id, dtype=float)


def fetch_macro() -> dict:
    out: dict = {}
    errors: dict = {}
    for sid in ("FEDFUNDS", "DGS10", "DFII10", "T10Y2Y"):
        try:
            s = fetch_fred_series(sid)
            out[sid] = {"value": _num(s.iloc[-1], 2), "date": s.index[-1].date().isoformat(),
                        "unit": "pp" if sid == "T10Y2Y" else "%"}
            if sid != "FEDFUNDS":  # daily series: ~22 business days ≈ 1 month
                out[sid]["chg_1m"] = _num(s.iloc[-1] - s.iloc[max(0, len(s) - 22)], 2)
                out[sid]["chg_1m_unit"] = "pp"
        except Exception as e:  # keep going; partial macro is still useful
            errors[sid] = str(e)[:120]
    try:
        cpi = fetch_fred_series("CPIAUCSL")
        last_date = cpi.index[-1]
        year_ago = last_date - pd.DateOffset(years=1)
        monthly = cpi.resample("MS").mean()
        comparison = monthly.get(year_ago)
        observed = comparison is not None and pd.notna(comparison)
        out["CPI_YOY"] = {"value": _num((cpi.iloc[-1] / comparison - 1) * 100, 2) if observed else None,
                          "date": last_date.date().isoformat(), "unit": "%",
                          "comparison_month": year_ago.date().isoformat(),
                          "status": "observed" if observed else "comparison_month_missing"}
    except Exception as e:
        errors["CPIAUCSL"] = str(e)[:120]

    for name, sym in (("DXY", "DX-Y.NYB"), ("VIX", "^VIX")):
        try:
            df = fetch_ohlcv(sym, "1d", "3mo")
            c = df["Close"]
            out[name] = {
                "value": _num(c.iloc[-1], 2),
                "chg_1m_pct": _num((c.iloc[-1] / c.iloc[max(0, len(c) - 22)] - 1) * 100, 2),
                "unit": "index",
                "chg_1m_unit": "%",
                "date": df.index[-1].date().isoformat(),
            }
        except Exception as e:
            errors[name] = str(e)[:120]

    if "DGS10" in out and "T10Y2Y" in out:
        out["curve_state"] = "inverted" if out["T10Y2Y"]["value"] < 0 else "normal"
    if errors:
        out["partial_errors"] = errors
    if not any(k for k in out if k not in ("partial_errors",)):
        raise ValueError(f"all macro sources failed: {errors}")
    return out


# --- sentiment ---------------------------------------------------------------------------------------------------

FNG_URL = "https://api.alternative.me/fng/"


def fetch_fear_greed() -> dict:
    def load():
        _, js = transport().http_get(FNG_URL, {"limit": 7})
        rows = js["data"]
        return {
            "value": int(rows[0]["value"]),
            "label": rows[0]["value_classification"],
            "avg_7d": round(sum(int(x["value"]) for x in rows) / len(rows), 1),
        }

    return cached("fng", ttl("daily"), load)


# --- CoinGecko ---------------------------------------------------------------------------------------------------

COINGECKO = "https://api.coingecko.com/api/v3"


def _coingecko_get(path: str, params: dict | None = None) -> dict:
    _, js = transport().http_get(f"{COINGECKO}{path}", params)
    return js


def fetch_onchain_lite(coin: str) -> dict:
    cid = coingecko_id(coin)

    def load():
        d = _coingecko_get(
            f"/coins/{cid}",
            {"localization": "false", "tickers": "false", "community_data": "false",
             "developer_data": "false", "sparkline": "false"},
        )
        md = d["market_data"]
        g = _coingecko_get("/global")["data"]
        mcap = md["market_cap"]["usd"]
        vol = md["total_volume"]["usd"]
        return {
            "coin": cid,
            "symbol": d.get("symbol", "").upper(),
            "price_usd": _num(md["current_price"]["usd"]),
            "market_cap_usd": _num(mcap),
            "market_cap_rank": d.get("market_cap_rank"),
            "volume_24h_usd": _num(vol),
            "volume_to_mcap": _num(vol / mcap if mcap else None),
            "dominance_pct": _num(g["market_cap_percentage"].get(d.get("symbol", "").lower()), 2),
            "ath_usd": _num(md["ath"]["usd"]),
            "ath_distance_pct": _num(md["ath_change_percentage"]["usd"], 2),
            "ath_date": (md.get("ath_date") or {}).get("usd", "")[:10],
            "chg_7d_pct": _num(md.get("price_change_percentage_7d"), 2),
            "chg_30d_pct": _num(md.get("price_change_percentage_30d"), 2),
            "circulating_supply": _num(md.get("circulating_supply")),
            "max_supply": _num(md.get("max_supply")),
            "total_mcap_usd": _num(g["total_market_cap"]["usd"]),
            "total_mcap_chg_24h_pct": _num(g.get("market_cap_change_percentage_24h_usd"), 2),
        }

    return cached(f"cg:{cid}", ttl("daily"), load)


# offline mode for subprocesses (e.g. the stdio MCP server under test)
if os.environ.get("SEXTANT_FIXTURES"):
    from core.data.fixture_transport import FixtureTransport

    _TRANSPORT = FixtureTransport(os.environ["SEXTANT_FIXTURES"])
