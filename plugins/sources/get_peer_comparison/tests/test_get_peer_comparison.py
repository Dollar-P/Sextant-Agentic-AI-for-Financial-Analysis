def test_equity_tools_reject_crypto(call):
    assert call("get_peer_comparison", ticker="BTC-USD")["error"].startswith("SEC capabilities")
