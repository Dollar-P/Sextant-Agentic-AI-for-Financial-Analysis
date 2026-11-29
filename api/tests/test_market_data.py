from __future__ import annotations

import math

import pandas as pd
import pytest

from api import market_data
from api.routes import market
from core import data, store


def test_fixture_search_blocks_explicit_remote(client, monkeypatch):
    monkeypatch.setattr(market, "remote_search", lambda *_: pytest.fail("remote search called while offline"))
    response = client.get("/api/tickers/search", params={"q": "bitcoin", "remote": True}).json()
    assert response["normalized_query"] == response["results"][0]["symbol"] == "BTC-USD"
    assert response["data_mode"] == "fixture" and response["remote_status"] == "offline"
    assert response["results"][0]["exchange"] is None


def test_live_lookup_is_opt_in_for_client_and_reports_errors(client, monkeypatch):
    monkeypatch.setattr(data, "_TRANSPORT", data.Transport())
    calls = []

    def lookup(query):
        calls.append(query)
        return [market._entry("NVD", "Example instrument", "yfinance")]

    monkeypatch.setattr(market, "remote_search", lookup)
    local = client.get("/api/tickers/search?q=NVD&remote=false").json()
    combined = client.get("/api/tickers/search?q=NVD&remote=true").json()
    assert local["remote_status"] == "not_requested" and calls == ["NVD"]
    assert combined["remote_status"] == "used" and {r["symbol"] for r in combined["results"]} == {"NVDA", "NVD"}

    def unavailable(_):
        raise TimeoutError

    monkeypatch.setattr(market, "remote_search", unavailable)
    fallback = client.get("/api/tickers/search?q=NVD&remote=true").json()
    assert fallback["remote_status"] == "unavailable" and fallback["results"] == local["results"]


@pytest.mark.parametrize("query", ["limit=0", "interval=bad", "period=invalid", "start=NaT", "start=2026-05-01&end=2025-01-01"])
def test_bad_history_inputs_return_validation_error(client, query):
    assert client.get(f"/api/history/NVDA?{query}").status_code == 422


def test_history_timeframe_and_coarser_window(client):
    recent = client.get("/api/history/NVDA?period=1mo").json()
    long = client.get("/api/history/NVDA?period=1y").json()
    assert recent["status"] == "ok" and recent["data_mode"] == "fixture"
    assert 2 <= len(recent["candles"]) < len(long["candles"])
    assert recent["requested_range"]["period"] == "1mo" and recent["price_adjustment"] == "adjusted"
    assert recent["provenance"]["observed_at"] == recent["provenance"]["as_of"] == recent["actual_range"]["end"]
    assert recent["provenance"]["fetched_at"] is None
    coarse = client.get("/api/history/NVDA?interval=15m&start=2026-11-12&end=2026-11-20").json()
    assert coarse["requested_interval"] == "15m" and coarse["interval"] == "1d" and len(coarse["candles"]) > 0
    assert client.get("/api/history/NVDA?start=2099-01-01").json()["status"] == "no_data"
    assert client.get("/api/history/UNAVAILABLE").json()["status"] == "no_data"


def test_history_null_volume_and_nonfinite_prices(client, monkeypatch):
    frame = pd.DataFrame([[10, 12, 9, 11, math.nan], [11, math.inf, 10, 11, 90]],
                         index=pd.to_datetime(["2026-11-24", "2026-11-25"], utc=True),
                         columns=["Open", "High", "Low", "Close", "Volume"])
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *_: frame)
    response = client.get("/api/history/NVDA").json()
    assert response["status"] == "ok" and len(response["candles"]) == 1
    assert response["candles"][0]["volume"] is None and response["actual_range"]["end"].startswith("2026-11-24")


def test_analyst_categories_and_fresh_db(client, monkeypatch, tmp_path):
    path = tmp_path / "empty.db"
    monkeypatch.setenv("SEXTANT_DB", str(path))
    results = {category: client.get(f"/api/assets/NVDA/data/{category}").json()
               for category in ("technical", "fundamentals", "macro", "news")}
    assert all(r["symbol"] == "NVDA" and r["data_mode"] == "fixture" and r["data"] for r in results.values())
    tech = {m["id"]: m for m in results["technical"]["data"]}
    assert tech["rsi"]["plugin_version"] and tech["rsi"]["source"]["observed_at"] and tech["sma200"]["unit"] == "price"
    assert tech["rsi"]["signal_label"] in {"oversold", "bearish", "neutral", "bullish", "overbought"}
    fund = {m["id"]: m for m in results["fundamentals"]["data"]}
    assert fund["market_cap"]["unit"] == "USD" and fund["gross_margin"]["value"] == pytest.approx(74.92)
    assert fund["gross_margin"]["source"]["observed_at"] is None
    macro = {m["id"]: m for m in results["macro"]["data"]}
    assert macro["T10Y2Y"]["unit"] == "pp" and macro["DGS10"]["source"]["url"].endswith("/DGS10")
    assert macro["DGS10"]["change_unit"] == "pp" and macro["VIX"]["change_unit"] == "%"
    assert macro["CPI_YOY"]["value"] is None and "2025-10" in macro["CPI_YOY"]["quality_note"]
    assert macro["DXY"]["source"]["source_id"] == "yfinance"
    assert results["news"]["data"][0]["headline"] and results["news"]["data"][0]["source"]["observed_at"]
    assert client.get("/api/assets/BTC/data/fundamentals").json()["status"] == "unsupported"
    assert client.get("/api/assets/NVDA/data/unknown").status_code == 422
    assert not path.exists()


def test_technical_warmup_and_missing_macro_values(client, monkeypatch):
    bars = data.fetch_ohlcv("NVDA", "1d", "1mo").tail(5)
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *_: bars)
    response = client.get("/api/assets/NVDA/data/technical").json()
    assert response["status"] == "no_data" and all(m["value"] is None for m in response["data"])
    monkeypatch.setattr(data, "fetch_macro", lambda: {"DGS10": {"value": 4.1, "date": "2026-11-24"}})
    partial = client.get("/api/assets/NVDA/data/macro").json()
    assert partial["status"] == "partial" and len(partial["issues"]) == 6
    assert market_data.finite(math.nan) is None


def test_live_and_fixture_caches_are_isolated(fresh_db, monkeypatch):
    recorded = data.transport()
    responses = []

    class FakeLive(data.Transport):
        def yf_info(self, ticker):
            responses.append(ticker)
            return {"shortName": "Live stub", "currency": "USD", "marketCap": 10}

    store.cache_set("fund:NVDA", {"name": "Old cache"}, 60)
    recorded_name = data.fetch_fundamentals("NVDA")["name"]
    assert recorded_name != "Old cache" and store.cache_get("live:v1:fund:NVDA") is None
    monkeypatch.setattr(data, "_TRANSPORT", FakeLive())
    assert data.fetch_fundamentals("NVDA")["name"] == "Live stub"
    monkeypatch.setattr(data, "_TRANSPORT", recorded)
    assert data.fetch_fundamentals("NVDA")["name"] == recorded_name
    monkeypatch.setattr(data, "_TRANSPORT", FakeLive())
    assert data.fetch_fundamentals("NVDA")["name"] == "Live stub" and responses == ["NVDA"]
