"""McpExecutor (core/tools.py) against the sextant-data server: get_indicators("BTC-USD", "1h") over stdio and in
process, through the client the pipeline uses for MCP servers. Ported from Funny Oracle tests/test_mcp_client.py
(assertions unchanged); the stdio server runs offline on the recorded fixtures (SEXTANT_FIXTURES)."""
from __future__ import annotations

import anyio
import pytest

from conftest import FIXTURES
from core.config import load_mcp_servers
from core.tools import McpExecutor

EXPECTED = {"get_price_history", "get_indicators", "get_fundamentals", "get_macro",
            "get_news", "get_sentiment", "get_onchain_lite"}


def _run(target, run_id=None):
    async def go():
        async with McpExecutor(target, run_id=run_id) as mc:
            tools = await mc.list_tools()
            assert EXPECTED <= {t.name for t in tools}
            spec = next(t for t in tools if t.name == "get_indicators")
            assert "ticker" in spec.input_schema["properties"]
            data, call = await mc.call("get_indicators", {"ticker": "BTC-USD", "interval": "1h"})
            assert data.get("error") is None, data
            assert 0 <= data["data"]["rsi14"] <= 100
            assert call.tool == "get_indicators" and call.result_bytes > 0 and call.error is None
            bad, bad_call = await mc.call("get_indicators", {"ticker": "BTC-USD", "interval": "7m"})
            assert bad["data"] is None and bad_call.error
            return call

    return anyio.run(go)


def test_stdio_get_indicators_btc_1h(tmp_path, monkeypatch):
    monkeypatch.setenv("SEXTANT_FIXTURES", str(FIXTURES))
    monkeypatch.setenv("SEXTANT_DB", str(tmp_path / "stdio.db"))
    server = next(s for s in load_mcp_servers().servers if s.id == "sextant-data")
    server = server.model_copy(update={"env_passthrough": ["SEXTANT_DB", "SEXTANT_FIXTURES"]})
    _run(server)


def test_in_process_get_indicators_btc_1h(fresh_db):
    from mcp_server.server import mcp

    call = _run(mcp, run_id="mcp1")
    from core.tools import load_snapshots

    snaps = load_snapshots("mcp1")
    assert call.snapshot_id and snaps[0]["tool"] == "get_indicators"          # external results are snapshotted
    assert snaps[0]["data"]["data"]["rsi14"] is not None


@pytest.mark.parametrize("unused", [None])
def test_prefixed_tool_names(fresh_db, unused):
    from mcp_server.server import mcp

    async def go():
        async with McpExecutor(mcp, prefix="ext") as mc:
            names = {t.name for t in await mc.list_tools()}
            assert "ext:get_macro" in names
            data, call = await mc.call("ext:get_macro", {})
            assert data.get("error") is None and call.tool == "ext:get_macro"

    anyio.run(go)
