"""Ported from Funny Oracle tests/test_mcp_tools.py (live → recorded fixtures; assertions unchanged)."""
import json

import pytest


def _ok(res: dict) -> dict:
    assert "as_of" in res
    assert res.get("error") is None, res.get("error")
    assert res["data"] is not None
    size = len(json.dumps(res, separators=(",", ":")))
    assert size <= 2048 + 256, f"response too large: {size} bytes"
    return res["data"]


TICKERS = ["NVDA", "BTC-USD", "GC=F"]

@pytest.mark.parametrize("ticker", TICKERS)
def test_price_history_daily(call, ticker):
    d = _ok(call("get_price_history", ticker=ticker, interval="1d"))
    s = d["summary"]
    assert s["last"] > 0 and s["n_bars"] > 200
    assert 5 <= len(d["bars"]) <= 20
    assert len(d["bars"][0]) == len(d["bar_columns"])


def test_price_history_1m_btc(call):
    d = _ok(call("get_price_history", ticker="BTC-USD", interval="1m"))
    assert d["summary"]["n_bars"] > 100


def test_bad_ticker_returns_error_not_raise(call):
    res = call("get_price_history", ticker="ZZZZNOTREAL123")
    assert res["data"] is None and res["error"] and res["as_of"]


def test_provenance_and_trace(call):
    env, res, tc = call.full("get_price_history", ticker="NVDA")
    assert res.provenance.source_id == "yfinance" and res.provenance.point_in_time is True
    assert res.provenance.as_of is not None and "finance.yahoo.com/quote/NVDA" in res.provenance.url
    assert tc.tool == "get_price_history" and tc.error is None and tc.result_bytes == len(json.dumps(env, separators=(",", ":")))
