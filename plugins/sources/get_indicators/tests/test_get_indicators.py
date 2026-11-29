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
def test_indicators_daily(call, ticker):
    d = _ok(call("get_indicators", ticker=ticker, interval="1d"))
    assert 0 <= d["rsi14"] <= 100
    assert d["sma"]["sma200"] is not None
    assert d["atr14"] > 0
    assert d["levels"]["support"] and d["levels"]["resistance"]


def test_indicators_intraday_btc(call):
    d = _ok(call("get_indicators", ticker="BTC-USD", interval="1h"))
    assert 0 <= d["rsi14"] <= 100


def test_bad_interval_returns_error(call):
    res = call("get_indicators", ticker="NVDA", interval="7m")
    assert res["data"] is None and "interval" in res["error"]


def test_compute_all_too_short():
    import pandas as pd

    from core.registry import default_registry

    tool = default_registry().get("source", "get_indicators").module
    df = pd.DataFrame({"Open": [1.0] * 10, "High": 1.0, "Low": 1.0, "Close": 1.0, "Volume": 1.0})
    with pytest.raises(ValueError):
        tool.compute_bundle(df)
