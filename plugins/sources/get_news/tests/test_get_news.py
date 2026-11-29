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
def test_news(call, ticker):
    d = _ok(call("get_news", ticker=ticker, limit=5))
    assert d["count"] == len(d["items"])
    for it in d["items"]:
        assert it["headline"]
        assert it["relevance"] in {"issuer", "market_context"}


def test_issuer_matches_ticker_tags_and_whole_names():
    from core.data import _issuer_match

    assert _issuer_match("NVDA", "Semiconductor industry report", {}, {"finance": {"stockTickers": [{"symbol": "NVDA"}]}})
    assert _issuer_match("NVDA", "Analysts discuss Nvidia's outlook", {}, {})
    assert not _issuer_match("NVDA", "Report on ENVDAX shares", {}, {})
    assert not _issuer_match("NVDA", "Walmart stock rises", {"relatedTickers": ["WMT"]}, {})


def test_limit_is_clamped(call):
    assert len(_ok(call("get_news", ticker="NVDA", limit=0))["items"]) == 1
