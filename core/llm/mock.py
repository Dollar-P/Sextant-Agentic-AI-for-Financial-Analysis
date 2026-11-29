"""Mock provider: deterministic, offline replies shaped by the requested schema. No model, no network, cost 0.

Used by `cli.py run ... --mock` and by tests, so every stage, snapshot and record runs without an LLM. It behaves
like a disciplined analyst:
- turn 1 calls up to two granted tools (real source plugins; recorded fixtures in tests);
- the answer cites only numbers that appear in those tool results;
- key points carry ▲/▼ tags consistent with the sign of the score.
Scores are a stable hash of (agent, ticker), so runs are repeatable. Usage rows are logged with price 0.

Funny Oracle's MOCK_LLM replayed stored predictions (api/mock_runner.py); replaying stored runs as live event
streams returns with the API (P5).
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from core.contracts import (AgentOutput, DebateOutput, KeyLevels, NewsBrief, ScenarioProbs, ToolCall,
                            VerdictOutput)
from core.cost import Usage
from core.llm.gateway import AgentResult, exec_tool

_TICKER = re.compile(r"Analyze (\S+) for the next|Research news for (\S+)\.|about (\S+) \(|for (\S+) \(")
_INTERVAL = re.compile(r'Suggested price interval for this horizon: "([^"]+)"')
_ASSET = re.compile(r"\((stock|crypto|gold)\)")


def _h(*parts: str) -> float:
    """Stable number in [0, 1) from strings."""
    d = hashlib.sha256("|".join(parts).encode()).digest()
    return int.from_bytes(d[:8], "big") / 2 ** 64


def _numbers(obj: Any, path: str = "", out: list | None = None) -> list[tuple[str, float]]:
    out = [] if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            _numbers(v, f"{path}.{k}" if path else k, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            _numbers(v, f"{path}[{i}]", out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append((path, obj))
    return out


def _fmt(x: float) -> str:
    return f"{x:g}" if abs(x) < 1e6 else f"{x:,.0f}"


def _args_for(spec, ticker: str, asset: str, interval: str) -> dict | None:
    props = (spec.input_schema or {}).get("properties") or {}
    args: dict = {}
    for name in (spec.input_schema or {}).get("required") or []:
        if name == "ticker":
            args["ticker"] = ticker
        elif name == "coin":
            args["coin"] = ticker
        elif name == "asset_type":
            args["asset_type"] = asset
        elif name == "query":
            args["query"] = f"{ticker} news"
        else:
            return None                                   # e.g. fetch_url needs a URL the mock does not have
    if "interval" in props and interval:
        args["interval"] = interval
    if "ticker" in props and "ticker" not in args and asset:
        args["ticker"] = ticker
    return args


class MockBackend:
    def __init__(self, llm, client: Any = None):
        self.llm = llm

    async def probe(self, model: str, feature: str) -> tuple[bool, bool]:
        return False, True                                # no provider search: the pipeline uses news_tool

    async def run(self, *, agent, system, user, schema, model, specs, executor, enable_search, max_turns,
                  thinking) -> AgentResult:
        text_all = system + "\n" + user
        m = _TICKER.search(text_all)
        ticker = next((g for g in (m.groups() if m else ()) if g), "ASSET")
        asset = (_ASSET.search(text_all).group(1) if _ASSET.search(text_all) else "stock")
        iv = _INTERVAL.search(user).group(1) if _INTERVAL.search(user) else "1d"

        trace: list[ToolCall] = []
        results: list[tuple[str, dict]] = []
        allowed = {s.name for s in specs}
        if specs and max_turns > 0:
            for spec in specs[:2]:
                args = _args_for(spec, ticker, asset, iv)
                if args is None:
                    continue
                data, tc = await exec_tool(executor, spec.name, args, allowed)
                trace.append(tc)
                if isinstance(data, dict) and data.get("data") is not None:
                    payload = data["data"]
                    if tc.evidence_id and isinstance(payload, dict):
                        payload = {**payload, "evidence_id": tc.evidence_id}
                    results.append((spec.name, payload))
        out = self._answer(schema, agent, ticker, results, text_all)
        payload = out.model_dump_json()
        u = Usage(model, input_tokens=len(text_all) // 4, output_tokens=len(payload) // 4)
        cost = self.llm._account(u, agent)
        return AgentResult(output=out, text=payload, trace=trace, usage=u, cost_usd=cost, model=model)

    # --- schema-shaped answers ----------------------------------------------------------------------------------
    def _answer(self, schema, agent: str, ticker: str, results: list[tuple[str, dict]], prompt: str):
        if issubclass(schema, AgentOutput):
            return schema.model_validate(self._analyst(agent, ticker, results))
        if issubclass(schema, VerdictOutput):
            adj = round((_h("judge", ticker) - 0.5) * 0.2, 3)
            return schema.model_validate({
                "adjustment": adj, "final_confidence": 0.55, "headline": f"Mock committee view on {ticker}",
                "summary": "Deterministic mock verdict.", "key_risks": ["mock risk A", "mock risk B"],
                "thesis": "Mock thesis based on the analyst reports.", "invalidation": "A close beyond the band.",
                "catalysts": []})
        if issubclass(schema, DebateOutput):
            side = "bull" if "BULL" in prompt else "bear"
            return schema.model_validate({"argument": f"Mock {side} argument for {ticker}.",
                                          "strongest_opponent_point": f"Mock point against the {side}."})
        if issubclass(schema, NewsBrief):
            timeline = next((doc.get("items") for name, doc in results if name == "get_event_timeline"), None) or []
            if timeline:
                return schema.model_validate({"bullets": [f'{row["value"]["headline"]} [{row["id"]}]'
                                                         for row in timeline[:5] if row.get("id")], "links": []})
            items = next((d.get("items") for n, d in results if n == "get_news" and isinstance(d, dict)), None) or []
            bullets = [it.get("headline", "") for it in items[:5] if it.get("headline")] or [f"No mock news for {ticker}"]
            return schema.model_validate({"bullets": bullets, "links": [it.get("link") for it in items[:5]
                                                                         if it.get("link")]})
        # any other schema (e.g. an agent's custom output): its defaults must suffice
        return schema.model_validate({})

    def _analyst(self, agent: str, ticker: str, results: list[tuple[str, dict]]) -> dict:
        score = round((_h(agent, ticker) - 0.5) * 1.2, 2)          # [-0.6, 0.6]
        conf = round(0.5 + _h("conf", agent, ticker) * 0.3, 2)
        tag = "▲ " if score > 0 else "▼ " if score < 0 else "• "
        nums = [(tool, path, v) for tool, d in results for path, v in _numbers(d) if path and "bars" not in path][:3]
        refs = {name: doc.get("evidence_id") for name, doc in results}
        points = [f"{tag}{tool} {path} = {_fmt(v)}" + (f" [{refs[tool]}]" if refs.get(tool) else "")
                  for tool, path, v in nums]
        while len(points) < 3:
            points.append(f"• no further tool data ({len(points) + 1})")
        levels = next((d.get("levels") for n, d in results if n == "get_indicators" and isinstance(d, dict)), None) or {}
        return {
            "score": score, "confidence": conf, "key_points": points, "reasoning": f"Mock {agent} view of {ticker}.",
            "sources": [n for n, _ in results],
            "scenario_probs": ScenarioProbs(bull=0.4 + score / 3, base=0.4, bear=0.2 - score / 3).normalized().model_dump(),
            "key_levels": KeyLevels(support=list(levels.get("support") or []),
                                    resistance=list(levels.get("resistance") or [])).model_dump(),
            "invalidation": "A daily close beyond the nearest level against this view.",
        }

