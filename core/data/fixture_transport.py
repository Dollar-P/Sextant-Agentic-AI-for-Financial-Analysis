"""Offline transport backed by recorded fixtures (tests/fixtures/sources/*.json; see scripts/record_fixtures.py).

Install it with `core.data.set_transport(FixtureTransport(folder))`, or set `SEXTANT_FIXTURES=<folder>` before
`core.data` is imported (the stdio MCP server test does this). Behaviour mimics the live services:
- an unknown ticker → empty DataFrame, as yfinance returns;
- an unrecorded HTTP request → error.
A shorter `period` than recorded → the tail of the recorded bars.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from core.data import Transport

_PERIOD = re.compile(r"^(\d+)(d|mo|y)$")


def ohlcv_name(ticker: str, interval: str) -> str:
    return "ohlcv__" + re.sub(r"[^A-Za-z0-9]", "_", ticker) + "__" + interval


def http_key(url: str, params: dict | None) -> str:
    p = {k: v for k, v in sorted((params or {}).items()) if k != "api_key"}
    raw = url + ("?" + "&".join(f"{k}={v}" for k, v in p.items()) if p else "")
    return "http__" + re.sub(r"[^A-Za-z0-9]+", "_", raw.split("://", 1)[-1]).strip("_")[:120]


def _offset(period: str) -> pd.DateOffset | None:
    m = _PERIOD.match(period or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return pd.DateOffset(days=n) if unit == "d" else pd.DateOffset(months=n) if unit == "mo" else pd.DateOffset(years=n)


class FixtureTransport(Transport):
    name = "fixtures"

    def __init__(self, folder: Path | str):
        self.folder = Path(folder)
        self.calls: list[tuple[str, Any]] = []

    def _load(self, name: str) -> dict | None:
        p = self.folder / f"{name}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def yf_history(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        self.calls.append(("yf_history", (ticker, period, interval)))
        doc = self._load(ohlcv_name(ticker, interval))
        if doc is None:
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
        p = doc["payload"]
        df = pd.DataFrame(p["data"], index=pd.to_datetime(p["index"], utc=True),
                          columns=["Open", "High", "Low", "Close", "Volume"])
        off = _offset(period)
        if off is not None and len(df):
            df = df[df.index > df.index[-1] - off]
        return df

    def yf_info(self, ticker: str) -> dict:
        self.calls.append(("yf_info", ticker))
        doc = self._load(f"info__{re.sub(r'[^A-Za-z0-9]', '_', ticker)}")
        return dict(doc["payload"]) if doc else {}

    def yf_news(self, ticker: str) -> list:
        self.calls.append(("yf_news", ticker))
        doc = self._load(f"news__{re.sub(r'[^A-Za-z0-9-]', '_', ticker)}")
        return list(doc["payload"]) if doc else []

    def http_get(self, url: str, params: dict | None = None) -> tuple[str, Any]:
        self.calls.append(("http_get", (url, params)))
        doc = self._load(http_key(url, params))
        if doc is None:
            raise ConnectionError(f"no fixture for GET {url} (offline transport)")
        return doc["payload"]["text"] or "", doc["payload"]["json"]

    def provider_get(self, url: str, params: dict, headers: dict, timeout: float) -> tuple[str, Any]:
        # New transports may supply provider-specific fixture matching. Never invoke live access.
        return self.http_get(url, params)

    def exchange_bars(self, symbol: str, interval: str, since: int, limit: int, timeout: float) -> list:
        self.calls.append(("exchange_bars", (symbol, interval, since, limit)))
        fixture = self._load("coinbase__" + symbol.replace("/", "_") + "__" + interval)
        if fixture is None:
            raise ConnectionError("no recorded exchange bars")
        return [row for row in fixture["payload"] if row[0] >= since][:limit]
