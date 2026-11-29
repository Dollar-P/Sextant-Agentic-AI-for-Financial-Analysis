def test_tool_rejects_unknown_arguments(call):
    result = call("get_relative_strength", ticker="AAPL", limit=99)
    assert result["data"] is None
    assert result["error"].startswith("invalid arguments")
