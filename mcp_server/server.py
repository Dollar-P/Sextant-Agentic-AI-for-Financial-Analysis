"""sextant-data: an MCP server exposing every enabled source plugin as an MCP tool (stdio).

    python -m mcp_server.server
    claude mcp add sextant-data -- <venv python> -m mcp_server.server      # run from the repo root

Ported from Funny Oracle mcp_server/server.py (market-data-mcp). The tool names, arguments and envelopes are
unchanged: {"as_of", "data"} on success, {"as_of", "error", "data": null} on failure (never raises). Tools are now
generated from the source plugins' manifests and run through core.sources.run_source, the same path in-app agents
use.
"""
from __future__ import annotations

import inspect
import logging
import sys
from pathlib import Path
from typing import Any

# stdio transport: stdout carries JSON-RPC only. All logging goes to stderr.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x; formerly FastMCP)

from core.registry import Registry, default_registry  # noqa: E402
from core.sources import SourceContext, run_source  # noqa: E402

_PY = {"string": str, "integer": int, "number": float, "boolean": bool, "object": dict, "array": list}


def _annotation(spec: dict) -> Any:
    t = spec.get("type", "string")
    types = t if isinstance(t, list) else [t]
    py = [_PY[x] for x in types if x in _PY]
    ann: Any = py[0] if py else Any
    if "null" in types:
        ann = ann | None
    return ann


def _tool_fn(plugin, ctx: SourceContext):
    """An async function whose signature mirrors the plugin's input_schema (the MCP SDK builds schemas from it)."""
    schema = plugin.manifest.input_schema
    props: dict = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    params, ann = [], {}
    for name in sorted(props, key=lambda n: (n not in required, list(props).index(n))):
        spec = props[name]
        a = _annotation(spec)
        default = inspect.Parameter.empty if name in required else spec.get("default")
        if name not in required and default is None:
            a = a | None
        params.append(inspect.Parameter(name, inspect.Parameter.POSITIONAL_OR_KEYWORD, default=default, annotation=a))
        ann[name] = a

    async def tool(**kwargs):
        args = {k: v for k, v in kwargs.items() if k in props}
        env, _res, _call = await run_source(plugin, args, ctx)
        return env

    tool.__name__ = plugin.manifest.tool_name
    tool.__doc__ = plugin.manifest.description
    tool.__signature__ = inspect.Signature(params, return_annotation=dict)  # type: ignore[attr-defined]
    tool.__annotations__ = {**ann, "return": dict}
    return tool


def build_server(registry: Registry | None = None) -> MCPServer:
    reg = registry or default_registry()
    mcp = MCPServer("sextant-data", instructions="Market data for stocks, crypto and gold. All responses are compact "
                                                  "JSON with an as_of timestamp.")
    ctx = SourceContext()
    for p in sorted(reg.plugins["source"].values(), key=lambda p: p.manifest.tool_name):
        if p.enabled:
            mcp.add_tool(_tool_fn(p, ctx), name=p.manifest.tool_name, description=p.manifest.description)
    return mcp


mcp = build_server()
TOOLS = sorted(p.manifest.tool_name for p in default_registry().plugins["source"].values() if p.enabled)


if __name__ == "__main__":
    mcp.run("stdio")
