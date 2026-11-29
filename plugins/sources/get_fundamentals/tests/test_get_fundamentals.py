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

def test_fundamentals_nvda(call):
    d = _ok(call("get_fundamentals", ticker="NVDA"))
    assert d["market_cap"] > 1e11
    assert "pe_trailing" in d or "pe_forward" in d


def test_no_fundamentals_is_an_error(call):
    res = call("get_fundamentals", ticker="ZZZZNOTREAL123")
    assert res["data"] is None and "no fundamentals" in res["error"]
