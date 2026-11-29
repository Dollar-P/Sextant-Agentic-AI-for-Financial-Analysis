"""Tool stack: in-process source executor (with snapshots), MCP client executor, point-in-time executor.

One executor interface (Funny Oracle core/llm.py::ToolExecutor):
    specs = await ex.list_tools()                 # list[ToolSpec]
    data, call = await ex.call(name, args)        # envelope dict, ToolCall; never raises

- `SourceExecutor`: runs enabled source plugins through core.sources.run_source, in process. With `run_id` it
  **always snapshots** every result with its provenance (Funny Oracle did that only for Pro runs). Replaces the
  per-run stdio MCP subprocess; external servers still use `McpExecutor`.
- `McpExecutor`: Funny Oracle core/mcp_client.py::MarketDataClient generalised to config/mcp_servers.yaml entries
  (stdio, or in-process for tests). Results are snapshotted with source_id "<server>:<tool>" (unverified source).
- `PointInTimeExecutor`: Funny Oracle evaluation/pit_executor.py. Only price history and indicators are offered,
  from daily bars whose close was final at `as_of`; everything else is refused and not even listed.
"""
from __future__ import annotations

import hashlib
import json
import time
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import pandas as pd

from core import calendar as cal
from core.contracts import Provenance, ToolCall
from core.registry import Registry, default_registry
from core.sources import SourceContext, run_source
from core.store import connect


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict


# --- snapshots --------------------------------------------------------------------------------------------------

def args_hash(tool: str, args: dict | None) -> str:
    """Same hash as Funny Oracle core/snapshots.py."""
    return hashlib.sha256(json.dumps([tool, args or {}], sort_keys=True, default=str).encode()).hexdigest()[:16]


def save_snapshot(run_id: str, tool: str, args: dict | None, envelope: dict, prov: Provenance | None) -> int:
    blob = zlib.compress(json.dumps(envelope, default=str, separators=(",", ":")).encode("utf-8"), 6)
    iso = (lambda d: d.isoformat(timespec="seconds") if d else None)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO snapshots (run_id, tool, args_hash, source_id, url, fetched_at, as_of, point_in_time,"
            " payload_zlib) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, tool, args_hash(tool, args), prov.source_id if prov else None, prov.url if prov else None,
             iso(prov.fetched_at) if prov else envelope.get("as_of"),
             iso(prov.as_of) if prov and prov.as_of else envelope.get("as_of"),
             int(bool(prov and prov.point_in_time)), blob))
        return int(cur.lastrowid)


def load_snapshots(run_id: str, tool: str | None = None) -> list[dict]:
    q, a = "SELECT * FROM snapshots WHERE run_id = ?", [run_id]
    if tool:
        q += " AND tool = ?"
        a.append(tool)
    with connect() as conn:
        rows = conn.execute(q + " ORDER BY id", a).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["data"] = json.loads(zlib.decompress(d.pop("payload_zlib")))
        out.append(d)
    return out


@dataclass
class ToolResult:
    name: str
    args: dict
    envelope: dict
    call: ToolCall
    provenance: Provenance | None = None


# --- in-process sources -----------------------------------------------------------------------------------------

class SourceExecutor:
    def __init__(self, registry: Registry | None = None, ctx: SourceContext | None = None, run_id: str | None = None,
                 only: set[str] | None = None):
        self.registry = registry or default_registry()
        self.ctx = ctx or SourceContext()
        self.run_id = run_id
        self.only = only
        self.results: list[ToolResult] = []      # every call of this run (checks, features, data_age read these)

    def _plugins(self) -> dict[str, Any]:
        out = {}
        for p in self.registry.plugins["source"].values():
            if p.enabled and (self.only is None or p.manifest.tool_name in self.only):
                m = p.manifest
                if m.data_domain:
                    if (m.data_domain not in self.ctx.research_domains or self.ctx.data_router is None
                            or self.ctx.asset_type not in m.asset_types
                            or (self.ctx.as_of is not None and not m.point_in_time)
                            or not self.ctx.data_router.eligible(m.data_capability, self.ctx.asset_type,
                                                                 historical=self.ctx.as_of is not None)):
                        continue
                out[m.tool_name] = p
        return out

    async def list_tools(self) -> list[ToolSpec]:
        return [ToolSpec(n, p.manifest.description, p.manifest.input_schema) for n, p in sorted(self._plugins().items())]

    async def call(self, name: str, args: dict | None = None) -> tuple[dict, ToolCall]:
        args = dict(args or {})
        p = self._plugins().get(name)
        if p is None:
            env = {"as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "error": f"unknown tool {name!r}", "data": None}
            tc = ToolCall(tool=name, args=args, error=env["error"])
            self.results.append(ToolResult(name, args, env, tc))
            return env, tc
        env, res, tc = await run_source(p, args, self.ctx)
        if self.ctx.data_router is not None and tc.error is None:
            from core.data.providers import digest

            tc.evidence_id = "ev-" + digest([name, args, env.get("data")])[:16]
            env["evidence_id"] = tc.evidence_id
            from core.sources import size

            tc.result_bytes = size(env)
        if self.run_id and tc.error is None:
            try:
                tc.snapshot_id = save_snapshot(self.run_id, name, args,
                                               {**env, "evidence": res.evidence} if res.evidence else env,
                                               res.provenance)
            except Exception:  # snapshotting must never break a run
                pass
        self.results.append(ToolResult(name, args, env, tc, res.provenance))
        return env, tc


# --- external MCP servers ---------------------------------------------------------------------------------------

def _parse_result(res: Any) -> dict:
    """CallToolResult → dict. Prefers structured content, falls back to text JSON (Funny Oracle mcp_client)."""
    sc = getattr(res, "structured_content", None)
    if isinstance(sc, dict):
        if set(sc) == {"result"} and isinstance(sc["result"], dict):
            return sc["result"]
        return sc
    for block in getattr(res, "content", None) or []:
        text = getattr(block, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"error": text[:300], "data": None}
    if getattr(res, "is_error", False):
        return {"error": "tool call failed", "data": None}
    return {"error": "empty tool result", "data": None}


class McpExecutor:
    """Client for one MCP server from config/mcp_servers.yaml (or an in-process server object for tests)."""

    def __init__(self, server: Any, run_id: str | None = None, prefix: str | None = None, read_timeout: float = 60.0):
        from mcp import Client, StdioServerParameters

        self.id = getattr(server, "id", None) or prefix or "mcp"
        self.prefix = prefix
        if hasattr(server, "resolved_command"):            # a config McpServer entry (stdio)
            cmd = server.resolved_command()
            target: Any = StdioServerParameters(command=cmd[0], args=cmd[1:], cwd=str(server.resolved_cwd()),
                                                env={**__import__("os").environ, **server.resolved_env()})
            read_timeout = server.read_timeout_s
        else:                                             # an MCPServer object (in process)
            target = server
        self._client = Client(target, read_timeout_seconds=read_timeout)
        self._tools: list[ToolSpec] | None = None
        self.run_id = run_id

    async def __aenter__(self) -> "McpExecutor":
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc) -> None:
        await self._client.__aexit__(*exc)

    def _name(self, n: str) -> str:
        return f"{self.prefix}:{n}" if self.prefix else n

    async def list_tools(self) -> list[ToolSpec]:
        if self._tools is None:
            res = await self._client.list_tools()
            self._tools = [ToolSpec(self._name(t.name), t.description or "",
                                    dict(t.input_schema or {"type": "object", "properties": {}})) for t in res.tools]
        return self._tools

    async def call(self, name: str, args: dict | None = None) -> tuple[dict, ToolCall]:
        """Call a tool; never raises."""
        args = args or {}
        raw = name.split(":", 1)[1] if self.prefix and name.startswith(self.prefix + ":") else name
        t0 = time.perf_counter()
        try:
            data = _parse_result(await self._client.call_tool(raw, args))
        except Exception as e:  # transport / protocol failure → error envelope
            data = {"error": f"{type(e).__name__}: {e}"[:300], "data": None}
        latency = (time.perf_counter() - t0) * 1000
        text = json.dumps(data, separators=(",", ":"), default=str)
        call = ToolCall(tool=name, args=args, latency_ms=round(latency, 1), result_bytes=len(text),
                        error=data.get("error") if isinstance(data, dict) else None)
        if self.run_id and call.error is None:
            prov = Provenance(source_id=f"{self.id}:{raw}" if self.prefix else raw, url=None,
                              fetched_at=datetime.now(timezone.utc), params=args)
            try:
                call.snapshot_id = save_snapshot(self.run_id, name, args, data, prov)
            except Exception:
                pass
        return data, call


# --- point in time (evaluation/pit_executor.py) ------------------------------------------------------------------

ALLOWED = ("get_price_history", "get_indicators")
REFUSAL = "not available in backtest mode (point-in-time data only: price history and indicators)"
PERIOD_BARS = {"5d": 5, "1mo": 21, "3mo": 63, "6mo": 126, "1y": 252, "2y": 504, "5y": 1260}


class PointInTimeExecutor:
    def __init__(self, ticker: str, asset_type: str, as_of: datetime,
                 history: pd.DataFrame | Callable[[], pd.DataFrame], anonymize: bool = False,
                 registry: Registry | None = None, ctx: SourceContext | None = None):
        self.ticker, self.asset_type = ticker, asset_type
        self.as_of = as_of.astimezone(timezone.utc)
        self._history = history
        self._df: pd.DataFrame | None = None
        self.anonymize = anonymize
        self.calls: list[tuple[str, dict]] = []
        self.research: SourceExecutor | None = None
        self.results: list[ToolResult] = []
        self.registry = registry or default_registry()
        self.ctx = ctx or SourceContext()
        pit = self.ctx.settings.point_in_time
        self.indicator_bars, self.default_period = pit.indicator_bars, pit.price_history_default_period

    def bars(self) -> pd.DataFrame:
        """Daily bars whose close was final at as_of. The only data this executor ever reads."""
        if self._df is None:
            h = self._history() if callable(self._history) else self._history
            done = [cal.bar_close_time(self.asset_type, "1d", ts.to_pydatetime()) <= self.as_of for ts in h.index]
            self._df = h[done]
        return self._df

    async def list_tools(self) -> list[ToolSpec]:
        out = []
        for name in ALLOWED:
            p = next(q for q in self.registry.plugins["source"].values() if q.manifest.tool_name == name)
            out.append(ToolSpec(name, p.manifest.description + " (point in time)", p.manifest.input_schema))
        if self.research and not self.anonymize:
            out.extend(t for t in await self.research.list_tools() if t.name not in ALLOWED)
        return out

    async def call(self, name: str, args: dict | None = None) -> tuple[dict, ToolCall]:
        args = dict(args or {})
        self.calls.append((name, args))
        as_of = self.as_of.isoformat(timespec="seconds")
        if self.research and not self.anonymize and name not in ALLOWED and name in self.research._plugins():
            env, call = await self.research.call(name, args)
            self.results.append(next(r for r in reversed(self.research.results) if r.call is call))
            return env, call
        try:
            if name not in ALLOWED:
                raise PermissionError(f"{name} is {REFUSAL}")
            df = self.bars()
            if len(df) < 30:
                raise ValueError(f"only {len(df)} bars before {self.as_of.date()}")
            src = self.registry.get("source", name).module
            if name == "get_price_history":
                period = args.get("period") or self.default_period
                n = PERIOD_BARS.get(period, 63)
                data = src.price_history_payload(df.tail(n), self.ticker, "1d", period, self.ctx)
            else:
                data = {"ticker": self.ticker, "interval": "1d", "last_bar": df.index[-1].isoformat(),
                        **src.compute_bundle(df.tail(self.indicator_bars), "1d", self.registry)}
            if self.anonymize:
                data = self._anon(data, df)
            out = {"as_of": as_of, "data": data}
        except Exception as e:
            out = {"as_of": as_of, "error": f"{type(e).__name__}: {e}"[:300], "data": None}
        text = json.dumps(out, default=str, separators=(",", ":"))
        return out, ToolCall(tool=name, args=args, latency_ms=0.0, result_bytes=len(text), error=out.get("error"))

    def _anon(self, data: dict, df: pd.DataFrame) -> dict:
        """Replace the ticker and absolute dates (day 0 = the decision bar)."""
        last = df.index[-1]
        text = json.dumps(data, default=str).replace(self.ticker, "Asset A")
        for ts in df.index[-400:]:
            day = (ts - last).days
            text = text.replace(ts.strftime("%Y-%m-%d"), f"day {day}")
        return json.loads(text)

