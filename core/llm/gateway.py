"""LLM gateway: provider-independent agent loop entry point, tolerant JSON extraction, schema hints.

Ported from Funny Oracle core/llm.py (split: gateway here, providers in core/llm/providers/, mock in core/llm/mock.py).
JSON helpers, prompts and the agent-loop contract are unchanged:

    llm = LLM("gemini", run_id="...")
    res = await llm.run_agent(agent="technical", system=..., user=..., schema=AgentOutput, model=...,
                              tools=["get_indicators"], executor=executor, enable_search=False)

Loop: the model requests function calls → executor.call → function response → repeat until the model answers with
text. The text is parsed into `schema`; on failure, one in-conversation fix-up and then a JSON-mode conversion.
Every API call checks BudgetGuard.check_call() first; usage is recorded to llm_usage.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from core import cost
from core.contracts import ToolCall
from core.cost import BudgetGuard, Usage
from core.events import NULL_SINK, EventSink
from core.llm import settings as S

log = logging.getLogger(__name__)

_SEMAPHORES: dict[int, asyncio.Semaphore] = {}


def _semaphore() -> asyncio.Semaphore:
    """One semaphore per event loop (pytest / threads may create several loops). Cloud concurrency (models.yaml)."""
    loop = asyncio.get_running_loop()
    sem = _SEMAPHORES.get(id(loop))
    if sem is None:
        sem = _SEMAPHORES[id(loop)] = asyncio.Semaphore(S.cloud_concurrency())
    return sem


class ToolExecutor(Protocol):
    async def list_tools(self) -> list: ...
    async def call(self, name: str, args: dict | None = None) -> tuple[dict, ToolCall]: ...


@dataclass
class AgentResult:
    output: BaseModel | None
    text: str = ""
    trace: list[ToolCall] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    usage: Usage | None = None
    cost_usd: float = 0.0
    error: str | None = None
    searched: bool = False
    elapsed_s: float = 0.0
    reasoning: str = ""  # local reasoning models: the thinking text, kept apart from the answer
    model: str = ""      # model id actually used (provenance)


# --- JSON helpers ----------------------------------------------------------------

_FENCE = re.compile(r"```[ \t]*(?:json)?[ \t]*\n?(.*?)```", re.S | re.I)


_DECODER = json.JSONDecoder()


def _first_object(text: str) -> dict | None:
    """The first complete top-level {...} object in `text`, ignoring prose before and after it.

    Uses raw_decode from each '{' so braces inside strings, nested objects and trailing prose
    (even prose containing more braces) are handled correctly.
    """
    i = text.find("{")
    while i != -1:
        try:
            obj, _end = _DECODER.raw_decode(text, i)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
        i = text.find("{", i + 1)
    return None


def _candidates(text: str) -> list[str]:
    text = (text or "").strip().lstrip("\ufeff").strip()
    return [text, *(b.strip() for b in _FENCE.findall(text))]


def _extract_plain(text: str) -> dict | None:
    for candidate in _candidates(text):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):  # agent outputs are always objects
                return obj
        except (json.JSONDecodeError, ValueError):
            pass
        obj = _first_object(candidate)
        if obj is not None:
            return obj
    return None


_ESCAPED = re.compile(r'\\(["\\])')


def _string_literals(text: str) -> list[str]:
    """Decoded JSON string literals in `text` that look like they hold an object."""
    out: list[str] = []
    i = text.find('"')
    while i != -1 and len(out) < 5:
        try:
            val, end = _DECODER.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find('"', i + 1)
            continue
        if isinstance(val, str) and "{" in val:
            out.append(val)
        i = text.find('"', max(end, i + 1))
    return out


def _unescaped_variants(text: str) -> list[str]:
    """Texts to retry when the model escaped its JSON one level too many, e.g.
    `{\\"argument\\": \\"...\\"}` (escaped object) or `"{\\"argument\\": ...}"` (object inside a JSON string)."""
    variants: list[str] = []
    for c in _candidates(text):
        variants += _string_literals(c)               # a JSON string (alone or in prose) containing an object
        if '\\"' in c or "\\\\" in c:
            try:                                      # proper decoding (also handles \n, \t, \u\u2026)
                v = json.loads('"' + c + '"')
                if isinstance(v, str):
                    variants.append(v)
            except (json.JSONDecodeError, ValueError):
                pass
            variants.append(_ESCAPED.sub(r"\1", c))   # one level of \" and \\ only
    return list(dict.fromkeys(v for v in variants if v and v != text))


def extract_json(text: str, _depth: int = 0) -> Any:
    """Tolerant JSON extraction from model text, tried in order:

    1. the whole text as-is
    2. the contents of ```json / ``` fences (any case)
    3. the first complete outermost {...} object, ignoring leading/trailing prose
    4. the same after undoing one level of escaping: `\\"` / `\\\\`, or a JSON string literal that itself
       contains the object (twice at most, for doubly escaped output)
    """
    obj = _extract_plain(text)
    if obj is not None:
        return obj
    if _depth < 2:
        for v in _unescaped_variants(text):
            try:
                return extract_json(v, _depth + 1)
            except ValueError:
                continue
    raise ValueError("no JSON object found in model output")


def parse_output(text: str, schema: type[BaseModel]) -> BaseModel:
    return schema.model_validate(extract_json(text))


def strict_schema(schema: type[BaseModel]) -> dict:
    """JSON schema with every property required and no extras (for strict structured outputs)."""
    s = schema.model_json_schema()

    def fix(node):
        if isinstance(node, dict):
            node.pop("default", None)
            node.pop("title", None)
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            for v in node.values():
                fix(v)
        elif isinstance(node, list):
            for v in node:
                fix(v)

    fix(s)
    return s


FINAL_NUDGE = (
    "Tool budget exhausted. Do not call any more tools. Reply now with ONLY the final JSON object "
    "matching the required schema."
)


FORMAT_SYSTEM = (
    "Convert the analysis into JSON that matches the schema exactly. Copy every number, label and claim "
    "from the text; do not invent anything. If the text contains no concrete analysis, set confidence to 0 "
    "and say so in reasoning."
)


def fix_json_prompt(err: Exception) -> str:
    return (f"Your last reply could not be parsed as the required JSON ({str(err)[:200]}). "
            "Reply again with ONLY the JSON object — no prose, no code fence — keeping every number and label "
            "from your analysis. Do not call any more tools.")


def _schema_hint(schema: type[BaseModel]) -> str:
    return (
        "\n\nWhen you are done, reply with ONLY a JSON object (no prose, no code fence) matching this JSON schema:\n"
        + json.dumps(strict_schema(schema), separators=(",", ":"))
    )


# --- Facade ------------------------------------------------------------------------

PROVIDERS = ("gemini", "claude", "openai_compat", "mock")
ALIASES = {"local": "openai_compat"}


class ExecutionStopped(RuntimeError):
    """Managed execution stopped at a cooperative boundary."""


class LLM:
    def __init__(self, provider: str | None = None, run_id: str | None = None,
                 guard: BudgetGuard | None = None, client: Any = None, think_preset: str | None = None,
                 temperature: float | None = None, before_call=None, after_call=None):
        p = (provider or S.default_provider()).lower()
        self.provider = ALIASES.get(p, p)
        self.temperature = temperature      # None = provider default; research runs pass settings.temperature
        self.run_id = run_id
        self.guard = guard or BudgetGuard()
        self.before_call = before_call
        self.after_call = after_call
        self.think_preset = (think_preset or S.local("LOCAL_THINK_PRESET")).lower()  # local provider only
        if self.think_preset not in S.THINK_PRESETS:
            raise ValueError(f"think preset must be one of {S.THINK_PRESETS}")
        self.events: EventSink = NULL_SINK  # set per run by the pipeline
        if self.provider == "gemini":
            from core.llm.providers.gemini import GeminiBackend

            self.backend: _Backend = GeminiBackend(self, client)
        elif self.provider == "claude":
            from core.llm.providers.claude import ClaudeBackend

            self.backend = ClaudeBackend(self, client)
        elif self.provider == "openai_compat":
            from core.llm.providers.openai_compat import OpenAICompatBackend

            self.backend = OpenAICompatBackend(self, client)
        elif self.provider == "mock":
            from core.llm.mock import MockBackend

            self.backend = MockBackend(self, client)
        else:
            raise ValueError(f"unknown provider {self.provider!r} ({'|'.join(PROVIDERS)})")

    def _account(self, u: Usage, agent: str, *, started: float | None = None,
                 operation: str = "generation", **details) -> float:
        latency = (time.perf_counter() - started) * 1000 if started is not None else None
        telemetry = {"operation": operation, **details} if started is not None else None
        return cost.record(u, agent, self.run_id, provider=self.provider, latency_ms=latency, telemetry=telemetry)

    async def supports(self, model: str, feature: str) -> bool:
        """feature: 'search' | 'search+functions'. Cached for 7 days per model."""
        from core import store

        key = f"cap:{self.provider}:{model}:{feature}"
        hit = store.cache_get(key)
        if hit is not None:
            return bool(hit["ok"])
        ok, definitive = await self.backend.probe(model, feature)
        if definitive:
            store.cache_set(key, {"ok": ok}, 7 * 24 * 3600)
        return ok

    async def run_agent(self, *, agent: str, system: str, user: str, schema: type[BaseModel], model: str,
                        tools: list[str] | None = None, executor: ToolExecutor | None = None,
                        enable_search: bool = False, max_turns: int = S.MAX_AGENT_TURNS,
                        thinking: str = "low", prefer_order: bool = False) -> AgentResult:
        if not model:
            raise ValueError(f"no model configured for agent {agent!r}; see config/models.yaml")
        t0 = time.perf_counter()
        specs = []
        if tools and executor is not None:
            allowed = set(tools)
            discovered = {t.name: t for t in await executor.list_tools() if t.name in allowed}
            specs = ([discovered[name] for name in dict.fromkeys(tools) if name in discovered]
                     if prefer_order else list(discovered.values()))
            await self.events.emit("agent_tools", agent=agent, tools=[t.name for t in specs],
                                   user_bytes=len(user.encode("utf-8")))
        try:
            res = await self.backend.run(agent=agent, system=system + _schema_hint(schema), user=user,
                                         schema=schema, model=model, specs=specs, executor=executor,
                                         enable_search=enable_search, max_turns=max_turns, thinking=thinking)
        except (cost.BudgetExceeded, ExecutionStopped):
            raise
        except Exception as e:  # agent failure → caller drops it from the aggregate
            log.exception("agent %s failed", agent)
            res = AgentResult(output=None, error=f"{type(e).__name__}: {e}"[:400])
        res.elapsed_s = round(time.perf_counter() - t0, 2)
        res.model = res.model or model
        return res


class _Backend(Protocol):
    async def run(self, **kw) -> AgentResult: ...
    async def probe(self, model: str, feature: str) -> tuple[bool, bool]: ...


async def exec_tool(executor, name, args, allowed):
    """A model's tool call: refused unless granted to this agent (Funny Oracle GeminiBackend._exec)."""
    if name not in allowed or executor is None:
        return {"error": f"tool {name!r} is not available to this agent", "data": None}, ToolCall(
            tool=name, args=args, error="not allowed")
    return await executor.call(name, args)
