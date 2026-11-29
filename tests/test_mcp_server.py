"""mcp_server/server.py: every enabled source is an MCP tool; end-to-end over stdio, offline.

Ported from Funny Oracle tests/test_mcp_tools.py::test_stdio_server_lists_and_calls_tools (and
test_web_tools.py::test_tools_registered_with_mcp). The stdio server runs on the recorded fixtures through
SEXTANT_FIXTURES, launched with the command config/mcp_servers.yaml resolves ("{python}" → this interpreter)."""
from __future__ import annotations

import json
import os

import anyio

from conftest import FIXTURES
from core.config import load_mcp_servers

OLD_TOOLS = {"get_price_history", "get_indicators", "get_fundamentals", "get_macro", "get_news", "get_sentiment",
             "get_onchain_lite", "web_search", "fetch_url"}


def _payload(res) -> dict:
    sc = getattr(res, "structured_content", None)
    if isinstance(sc, dict):
        return sc.get("result", sc)
    return json.loads(res.content[0].text)


def test_tools_registered_with_mcp():
    from mcp_server import server

    assert OLD_TOOLS <= set(server.TOOLS)


def test_in_process_list_and_error_envelope():
    from mcp import Client

    from mcp_server.server import mcp

    async def run():
        async with Client(mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert OLD_TOOLS <= set(tools)
            assert tools["get_price_history"].input_schema["required"] == ["ticker"]
            out = _payload(await c.call_tool("get_sentiment", {"asset_type": "bonds"}))
            assert out["data"] is None and "asset_type must be" in out["error"] and out["as_of"]

    anyio.run(run)


def test_stdio_server_lists_and_calls_tools(tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    spec = next(s for s in load_mcp_servers().servers if s.id == "sextant-data")
    cmd = spec.resolved_command()
    env = {**os.environ, "SEXTANT_FIXTURES": str(FIXTURES), "SEXTANT_DB": str(tmp_path / "stdio.db")}
    env.pop("FRED_API_KEY", None)

    async def run():
        params = StdioServerParameters(command=cmd[0], args=cmd[1:], env=env, cwd=str(spec.resolved_cwd()))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                assert OLD_TOOLS <= tools
                res = await session.call_tool("get_indicators", {"ticker": "BTC-USD", "interval": "1h"})
                payload = _payload(res)
                assert payload["data"]["rsi14"] is not None

    anyio.run(run)


def test_script_path_works_from_any_directory(tmp_path):
    """`claude mcp add` does not set a cwd, so the registration should use the script path (adds the repo to sys.path)."""
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    from conftest import ROOT

    env = {**os.environ, "SEXTANT_FIXTURES": str(FIXTURES), "SEXTANT_DB": str(tmp_path / "stdio2.db")}

    async def run():
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server" / "server.py")], env=env,
                                       cwd=str(tmp_path))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                assert OLD_TOOLS <= {t.name for t in (await session.list_tools()).tools}

    anyio.run(run)
