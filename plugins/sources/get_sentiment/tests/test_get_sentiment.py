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

@pytest.mark.parametrize("asset_type,ticker", [("stock", "NVDA"), ("crypto", "BTC-USD"), ("gold", "GC=F")])
def test_sentiment(call, asset_type, ticker):
    d = _ok(call("get_sentiment", asset_type=asset_type, ticker=ticker))
    assert d["dist_from_52w_high_pct"] <= 0
    assert "vix" in d
    if asset_type == "crypto":
        assert 0 <= d["crypto_fear_greed"]["value"] <= 100


def test_bad_asset_type_returns_error(call):
    res = call("get_sentiment", asset_type="bonds")
    assert res["data"] is None and res["error"]
