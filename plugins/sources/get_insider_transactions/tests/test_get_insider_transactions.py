def test_tool_rejects_excessive_limit(call):
    assert call("get_insider_transactions", ticker="KO", limit=99)["error"].startswith("invalid arguments")
