def test_equity_tools_reject_crypto(call):
    assert call("get_valuation_metrics", ticker="BTC-USD")["error"].startswith("SEC capabilities")
