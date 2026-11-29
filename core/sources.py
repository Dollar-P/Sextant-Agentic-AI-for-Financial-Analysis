"""Source runner: calls a source plugin the way Funny Oracle's `safe_tool` called an MCP tool.

    envelope, result, call = await run_source(plugin, {"ticker": "NVDA"}, ctx)

1. Agent arguments are validated against the plugin's `input_schema`. An invalid call is an error envelope, not
   an exception.
2. `run(params, ctx)` receives the arguments merged over the `input_schema` defaults (the old tools'
   Python default arguments) and the resolved `params_schema` defaults.
3. Any exception becomes `{"as_of", "error", "data": null}`; the error text is capped at 300 chars, as before.
4. The LLM-facing envelope is `SourceResult.envelope()`, the old shape `{"as_of", "data"}`.
5. A ToolCall trace entry records latency, bytes and error. Payloads over `payload_max_bytes` + 256 are logged:
   the old tools trimmed themselves, and so do the ported plugins.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable

from jsonschema import Draft202012Validator

from core.contracts import SourceResult, ToolCall

log = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class SourceContext:
    """What a source plugin may use besides its params: settings, the clock, and the shared fetchers."""

    settings: Any = None
    now: Callable[[], datetime] = utcnow
    extras: dict[str, Any] = field(default_factory=dict)
    data_router: Any = None
    as_of: datetime | None = None
    research_domains: tuple[str, ...] = ()
    ticker: str | None = None
    asset_type: str | None = None
    tool_payload_limit: int | None = None

    def __post_init__(self):
        if self.settings is None:
            from core.config import load_settings

            self.settings = load_settings()

    @property
    def data(self):
        import core.data

        return core.data

    @property
    def max_tool_bytes(self) -> int:
        return self.settings.tools.max_tool_bytes

    @property
    def budget(self) -> int:
        """Bytes a payload may use inside the envelope (old: MAX_TOOL_BYTES - 60)."""
        return self.settings.tools.max_tool_bytes - self.settings.tools.envelope_margin_bytes


def size(obj: Any) -> int:
    return len(json.dumps(obj, separators=(",", ":"), default=str))


def _arg_error(schema: dict, args: dict) -> str | None:
    errors = sorted(Draft202012Validator(schema).iter_errors(args), key=lambda e: list(e.path))
    if not errors:
        return None
    e = errors[0]
    where = ".".join(str(p) for p in e.path)
    return f"invalid arguments: {where + ': ' if where else ''}{e.message}"


async def run_source(plugin, args: dict | None = None, ctx: SourceContext | None = None
                     ) -> tuple[dict, SourceResult, ToolCall]:
    ctx = ctx or SourceContext()
    args = dict(args or {})
    m = plugin.manifest
    t0 = time.perf_counter()
    err = _arg_error(m.input_schema, args)
    if not err and m.data_domain and ctx.ticker:
        from core.asset import normalize

        if normalize(args.get("ticker", "")) != ctx.ticker:
            err = "research evidence is scoped to the run asset"
    if err:
        res = SourceResult(error=err[:300])
    else:
        arg_defaults = {k: v["default"] for k, v in (m.input_schema.get("properties") or {}).items()
                        if isinstance(v, dict) and "default" in v}   # old tools: Python default arguments
        params = {**m.default_params(), **arg_defaults, **args}
        try:
            res = await plugin.module.run(params, replace(ctx, tool_payload_limit=m.payload_max_bytes))
            if not isinstance(res, SourceResult):
                res = SourceResult(error=f"{m.id}.run() returned {type(res).__name__}, not SourceResult")
        except Exception as e:  # never kill the agent (Funny Oracle safe_tool)
            res = SourceResult(error=f"{type(e).__name__}: {e}"[:300])
    env = res.envelope(ctx.now())
    n = size(env)
    if n > m.payload_max_bytes + 256:
        log.warning("%s payload is %d bytes (limit %d)", m.tool_name, n, m.payload_max_bytes)
    call = ToolCall(tool=m.tool_name, args=args, latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    result_bytes=n, error=env.get("error"))
    return env, res, call
