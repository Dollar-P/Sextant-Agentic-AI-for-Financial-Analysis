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

def test_onchain_lite_btc(call):
    d = _ok(call("get_onchain_lite", coin="BTC-USD"))
    assert d["coin"] == "bitcoin"
    assert d["market_cap_usd"] > 1e11
    assert d["ath_distance_pct"] <= 0
