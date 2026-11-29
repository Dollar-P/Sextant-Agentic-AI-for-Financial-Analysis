"""Compute feature plugins from their declared inputs (generic; no feature-specific code).

Input resolution:
    source:<tool>?k=v     → the tool's data, called through the run's executor (snapshotted, cached per run);
                            arguments: `ticker` / `coin` / `asset_type` filled from the run, plus fixed `k=v`
    feature:<id>          → that feature's outputs in context["features"][<id>] (computed first)
    bars:<interval>:<n>   → OHLCV of the run's ticker from the shared fetcher
    reports / context     → the run's analyst reports / run context (now, horizon_minutes, as_of per tool, …)
Disabled features are skipped. Each result records the snapshot ids it was computed from (provenance).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl

from core.contracts import AlgoInputs
from core.registry import Registry


def parse_source(spec: str) -> tuple[str, dict]:
    body = spec.split(":", 1)[1]
    tool, _, query = body.partition("?")
    return tool, dict(parse_qsl(query)) if query else {}


@dataclass
class FeatureResult:
    id: str
    version: str
    values: dict[str, Any]
    snapshot_ids: list[int] = field(default_factory=list)


class FeatureComputer:
    """Per-run feature computation with a per-run cache of tool calls and feature results."""

    def __init__(self, registry: Registry, executor, run_ctx: dict):
        self.registry, self.executor, self.ctx = registry, executor, run_ctx
        self._tool_cache: dict[str, tuple[dict | None, int | None]] = {}
        self.results: dict[str, FeatureResult] = {}

    async def _source(self, spec: str) -> tuple[dict | None, int | None]:
        tool, fixed = parse_source(spec)
        specs = {s.name: s for s in await self.executor.list_tools()}
        if tool not in specs:
            return None, None
        props = (specs[tool].input_schema or {}).get("properties") or {}
        args: dict[str, Any] = {}
        for name, value in (("ticker", self.ctx["ticker"]), ("coin", self.ctx["ticker"]),
                            ("asset_type", self.ctx["asset_type"])):
            if name in props:
                args[name] = value
        args.update(fixed)
        key = tool + repr(sorted(args.items()))
        if key not in self._tool_cache:
            env, tc = await self.executor.call(tool, args)
            self._tool_cache[key] = (env.get("data") if isinstance(env, dict) else None, tc.snapshot_id)
        return self._tool_cache[key]

    def _as_of_map(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for r in getattr(self.executor, "results", []):
            if r.provenance is not None and r.provenance.as_of is not None:
                out[r.name] = r.provenance.as_of.isoformat()
            elif isinstance(r.envelope, dict) and r.envelope.get("as_of") and r.envelope.get("data") is not None:
                out.setdefault(r.name, r.envelope["as_of"])
        return out

    async def compute(self, fid: str, reports: list | None = None) -> FeatureResult | None:
        if fid in self.results and not reports:
            return self.results[fid]
        p = self.registry.get("feature", fid)
        if p is None or not p.enabled:
            return None
        payloads: dict[str, dict] = {}
        bars: dict[str, Any] = {}
        snaps: list[int] = []
        context = {k: v for k, v in self.ctx.items()}
        for spec in p.manifest.inputs:  # type: ignore[attr-defined]
            if spec.startswith("source:"):
                data, sid = await self._source(spec)
                payloads[parse_source(spec)[0]] = data or {}
                if sid:
                    snaps.append(sid)
            elif spec.startswith("feature:"):
                dep = await self.compute(spec.split(":", 1)[1], reports)
                context.setdefault("features", {})[spec.split(":", 1)[1]] = dep.values if dep else {}
            elif spec.startswith("bars:"):
                import core.data as data

                iv = spec.split(":")[1]
                bars[iv] = data.fetch_ohlcv(self.ctx["ticker"], iv)
        context["as_of"] = self._as_of_map()
        out = p.module.compute(AlgoInputs(bars_by_interval=bars, payloads=payloads, reports=list(reports or []),
                                          context=context), p.manifest.default_params())
        res = FeatureResult(fid, p.manifest.version, out.values, snaps)
        self.results[fid] = res                           # report-based features: the latest computation is kept
        return res

    async def for_agent(self, feature_ids: list[str], reports: list | None = None) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for fid in feature_ids:
            r = await self.compute(fid, reports)
            if r is not None:
                out[fid] = r.values
        return out
