"""Normalized market observations with explicit instrument and feed identity."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, time, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo

import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from core import calendar
from core.data import fetch_ohlcv, transport
from core.data.providers import Adapter, Evidence, ProviderError

NY = ZoneInfo("America/New_York")
COINBASE_SYMBOLS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD"}


class Bar(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start: AwareDatetime
    end: AwareDatetime
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def coherent(self):
        if self.start >= self.end or not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("incoherent bar")
        return self


def evidence_bars(router, provider, capability, asset, cutoff, *, ticker, now, interval="1d", days=123, **_):
    if interval != "1d" or not 5 <= days <= 300:
        raise ProviderError("unsupported_interval_or_range")
    symbol = ticker
    start = (now - timedelta(days=days)).date()
    end = now.date()
    adjustment, currency, session = "unknown", None, "provider_defined_daily"
    fetched = now.isoformat()
    if provider == "yahoo":
        try:
            df = fetch_ohlcv(ticker, interval, "1y")
        except ValueError:
            raise ProviderError("no_bars") from None
        except Exception:
            raise ProviderError("upstream") from None
        records = [(ts.isoformat(), *row) for ts, row in zip(df.index, df.values.tolist())]
        url = f"https://finance.yahoo.com/quote/{symbol}/history"
        adjustment = "yahoo_auto_adjust"
        session = "yahoo_daily"
        venue = "provider_defined"
        # The legacy fetcher does not retain the underlying fetch timestamp.
        if transport().name != "live" and records:
            end = datetime.fromisoformat(records[-1][0]).date()
            start = end - timedelta(days=days)
    elif provider == "alpaca":
        if not re.fullmatch(r"[A-Z]{1,5}", ticker):
            raise ProviderError("unmapped_symbol")
        url = f"https://data.alpaca.markets/v2/stocks/{symbol}/bars"
        response = router.http(provider, url, {"timeframe": "1Day", "start": str(start), "end": str(end),
                                                "feed": "iex", "adjustment": "raw", "limit": 1000},
                               headers={"APCA-API-KEY-ID": "ALPACA_API_KEY",
                                        "APCA-API-SECRET-KEY": "ALPACA_SECRET_KEY"})
        payload = response["payload"]
        if payload.get("next_page_token"):
            raise ProviderError("truncated_bars")
        records = [(r["t"], r["o"], r["h"], r["l"], r["c"], r["v"]) for r in payload.get("bars") or []]
        adjustment, currency, venue, session = "raw", "USD", "IEX", "alpaca_iex_daily"
        fetched = response["fetched"]
    elif provider == "stooq":
        if not re.fullmatch(r"[A-Z]{1,5}", ticker):
            raise ProviderError("unmapped_symbol")
        symbol = ticker.lower() + ".us"
        url = "https://stooq.com/q/d/l/"
        response = router.http(provider, url, {"s": symbol, "i": "d",
                                               "d1": start.strftime("%Y%m%d"), "d2": end.strftime("%Y%m%d")})
        payload = response["payload"]
        if not isinstance(payload, str):
            raise ProviderError("unexpected_csv")
        if re.search(r"<(?:!doctype|html|script)|captcha|javascript|api.?key", payload[:1800], re.I):
            raise ProviderError("provider_access_restricted")
        if not payload.strip() or payload.strip().lower() == "no data":
            return []
        table = csv.DictReader(io.StringIO(payload.lstrip("\ufeff")))
        if not {"Date", "Open", "High", "Low", "Close"} <= set(table.fieldnames or ()):
            raise ProviderError("unexpected_csv")
        records = [(r["Date"], r["Open"], r["High"], r["Low"], r["Close"], r.get("Volume") or None) for r in table]
        currency, venue = "USD", "stooq_us"
        fetched = response["fetched"]
    else:
        symbol = COINBASE_SYMBOLS.get(ticker)
        if symbol is None:
            raise ProviderError("unmapped_symbol")
        since = int(datetime.combine(start, time.min, timezone.utc).timestamp() * 1000)
        response = router.fetch(provider, {"symbol": symbol, "interval": interval, "since": since},
                                lambda: transport().exchange_bars(symbol, interval, since, 300,
                                                                 router.config.providers[provider].timeout_s))
        records = [(datetime.fromtimestamp(r[0] / 1000, timezone.utc).isoformat(), *r[1:6])
                   for r in response["payload"]]
        url = f"https://www.coinbase.com/advanced-trade/spot/{symbol.replace('/', '-')}"
        adjustment, currency, venue, session = "raw", "USD", "Coinbase", "utc_24h"
        fetched = response["fetched"]

    bars = {}
    for timestamp, o, h, low, c, volume in records:
        label = datetime.fromisoformat(timestamp)
        if label.tzinfo is None:
            label = label.replace(tzinfo=timezone.utc)
        date = label.date()
        if not start <= date <= end:
            continue
        if provider == "stooq":
            label = datetime.combine(date, time.min, NY)
        closed = calendar.bar_close_time(asset, interval, label)
        # Some feeds can aggregate a daily equity bar beyond the core session.
        if asset == "stock" and provider != "yahoo":
            closed = max(closed, datetime.combine(label.astimezone(NY).date(), time(20), NY))
        if closed > now:
            continue
        bar = Bar(start=label, end=closed, open=o, high=h, low=low, close=c,
                  volume=volume if volume is not None and isfinite(float(volume)) else None)
        if label in bars and bars[label] != bar:
            raise ProviderError("conflicting_bars")
        bars[label] = bar
    if not bars:
        return []
    values = [b.model_dump(mode="json") for _, b in sorted(bars.items())]
    return [Evidence(field="ohlcv", provider=provider, url=url, reference=symbol, observation=max(bars),
                     fetched=fetched, value={"symbol": symbol, "interval": interval, "currency": currency,
                                            "exchange": venue, "adjustment": adjustment, "session": session,
                                            "bars": values})]


def volatility(router, provider, capability, asset, cutoff, **_):
    url = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
    response = router.http(provider, url)
    rows = list(csv.DictReader(io.StringIO(response["payload"])))
    out = []
    for row in rows[-25:]:
        day = datetime.strptime(row["DATE"], "%m/%d/%Y").date()
        val = float(row["CLOSE"])
        if isfinite(val):
            out.append(Evidence(field="vix_close", value=val, unit="index", provider=provider, url=url,
                                period_end=str(day), fetched=response["fetched"]))
    return out


ADAPTERS = (
    Adapter("yahoo", "1.0.0", {"bars": ("stock", "crypto", "gold"), "news": ("stock", "crypto", "gold")},
            load=lambda *args, **kwargs: dispatch_yahoo(*args, **kwargs)),
    Adapter("alpaca", "1.0.0", {"bars": ("stock",), "news": ("stock", "crypto")},
            ("ALPACA_API_KEY", "ALPACA_SECRET_KEY"), load=lambda *args, **kwargs: dispatch_alpaca(*args, **kwargs)),
    Adapter("stooq", "1.1.0", {"bars": ("stock",)}, load=evidence_bars),
    Adapter("coinbase", "1.0.0", {"bars": ("crypto",)}, load=evidence_bars),
    Adapter("cboe", "1.0.0", {"volatility": ("stock", "crypto", "gold")}, load=volatility),
)


def dispatch_yahoo(router, provider, capability, *args, **kwargs):
    from core.data.news import yahoo_news

    return (evidence_bars if capability == "bars" else yahoo_news)(router, provider, capability, *args, **kwargs)


def dispatch_alpaca(router, provider, capability, *args, **kwargs):
    from core.data.news import alpaca_news

    return (evidence_bars if capability == "bars" else alpaca_news)(router, provider, capability, *args, **kwargs)


def frame(evidence: Evidence) -> pd.DataFrame:
    bars = pd.DataFrame(evidence.value["bars"])
    bars.index = pd.to_datetime(bars.pop("start"), utc=True)
    return bars.rename(columns=str.title)
