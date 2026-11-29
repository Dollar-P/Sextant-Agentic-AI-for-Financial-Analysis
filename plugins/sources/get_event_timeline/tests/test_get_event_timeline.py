def test_tool_rejects_unknown_arguments(call):
    result = call("get_event_timeline", ticker="AAPL", limit=99)
    assert result["data"] is None
    assert result["error"].startswith("invalid arguments")
