"""Claude provider (anthropic SDK, optional), ported unchanged from Funny Oracle core/llm.py::ClaudeBackend.
No default models in v1 (MIGRATION D9): a Claude model must be chosen per run."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import time
from typing import Any

from pydantic import BaseModel, ValidationError

from core.contracts import STRICT_SCHEMAS, ToolCall
from core.cost import Usage
from core.llm import settings as S
from core.llm.gateway import (FINAL_NUDGE, FORMAT_SYSTEM, AgentResult, _semaphore, exec_tool, fix_json_prompt,
                              parse_output, strict_schema)

log = logging.getLogger(__name__)

class ClaudeBackend:
    def __init__(self, llm, client: Any = None):
        self.llm = llm
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.AsyncAnthropic(max_retries=3)
        return self._client

    async def _create(self, agent: str, *, operation: str = "generation", **kw):
        self.llm.guard.check_call()
        if self.llm.temperature is not None:
            kw.setdefault("temperature", self.llm.temperature)
        async with _semaphore():
            started = time.perf_counter()
            resp = await self.client.messages.create(**kw)
        u = resp.usage
        stu = getattr(u, "server_tool_use", None)
        usage = Usage(kw["model"], input_tokens=u.input_tokens or 0, output_tokens=u.output_tokens or 0,
                      search_calls=(getattr(stu, "web_search_requests", 0) or 0) if stu else 0,
                      cached_input_tokens=getattr(u, "cache_read_input_tokens", None))
        sources = sum(sum(bool(getattr(result, "url", None)) for result in block.content)
                      for block in resp.content if block.type == "web_search_tool_result" and isinstance(block.content, list))
        return resp, usage, self.llm._account(usage, agent, started=started, operation=operation,
                                             search_enabled=any(t.get("type", "").startswith("web_search") for t in kw.get("tools", [])),
                                             reported_search_queries=usage.search_calls, returned_sources=sources)

    async def run(self, *, agent, system, user, schema, model, specs, executor, enable_search, max_turns,
                  thinking) -> AgentResult:
        tools: list[dict] = [{"name": s.name, "description": s.description[:1000], "input_schema": s.input_schema}
                             for s in specs]
        if enable_search:
            tools.append(S.claude_search_tool())          # max_uses from config/models.yaml (3)
        allowed = {s.name for s in specs}
        messages: list[dict] = [{"role": "user", "content": user}]
        total, spent = Usage(model), 0.0
        trace: list[ToolCall] = []
        sources: list[str] = []
        text, searched = "", False

        for turn in range(max_turns + 1):
            final = turn == max_turns
            kw: dict[str, Any] = dict(model=model, max_tokens=16000, system=system, messages=messages,
                                      output_config={"effort": thinking or "low"})
            if tools:
                kw["tools"] = tools
                if final:
                    kw["tool_choice"] = {"type": "none"}
            resp, u, c = await self._create(agent, **kw)
            total, spent = total + u, spent + c
            messages.append({"role": "assistant", "content": resp.content})
            for b in resp.content:
                if b.type == "server_tool_use":
                    searched = True
                    await self.llm.events.emit("search", agent=agent, query=str((b.input or {}).get("query", "")))
                    trace.append(ToolCall(tool="web_search", args=dict(b.input or {})))
                elif b.type == "web_search_tool_result" and isinstance(b.content, list):
                    sources += [f"{r.title} | {r.url}" for r in b.content if getattr(r, "url", None)]
            if resp.stop_reason == "pause_turn" and not final:
                continue
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses or final:
                text = "".join(b.text for b in resp.content if b.type == "text")
                break
            results = await asyncio.gather(*(exec_tool(executor, b.name, dict(b.input or {}), allowed)
                                             for b in uses))
            blocks: list[dict] = []
            for b, (data, tc) in zip(uses, results):
                trace.append(tc)
                blocks.append({"type": "tool_result", "tool_use_id": b.id,
                               "content": json.dumps(data, default=str), "is_error": bool(tc.error)})
            if turn == max_turns - 1:
                blocks.append({"type": "text", "text": FINAL_NUDGE})
            messages.append({"role": "user", "content": blocks})

        output, error = None, None
        try:
            output = parse_output(text, schema)
        except (ValueError, ValidationError) as e:
            log.warning("agent %s: output not valid JSON (%s); asking it to fix in-conversation. text=%r",
                        agent, str(e)[:200], text[:600])
            messages.append({"role": "user", "content": fix_json_prompt(e)})
            kw = dict(model=model, max_tokens=16000, system=system, messages=messages,
                      output_config={"effort": thinking or "low"})
            if tools:
                kw.update(tools=tools, tool_choice={"type": "none"})
            resp, u, c = await self._create(agent, operation="repair", **kw)
            total, spent = total + u, spent + c
            fixed = "".join(b.text for b in resp.content if b.type == "text")
            try:
                output = parse_output(fixed, schema)
            except (ValueError, ValidationError) as e2:
                source_text = fixed if len(fixed) > len(text) else text
                if len(source_text.strip()) < 40:
                    error = f"no usable output after JSON fix-up: {e2}"[:300]
                else:
                    resp, u, c = await self._create(
                        agent, operation="repair", model=model, max_tokens=4000, system=FORMAT_SYSTEM,
                        messages=[{"role": "user", "content": source_text}],
                        output_config={"effort": "low",
                                       "format": {"type": "json_schema", "schema": strict_schema(schema)}},
                    )
                    total, spent = total + u, spent + c
                    try:
                        output = parse_output("".join(b.text for b in resp.content if b.type == "text"), schema)
                    except (ValueError, ValidationError) as e3:
                        error = f"invalid JSON output after retry: {e3}"[:300]

        return AgentResult(output=output, text=text, trace=trace, sources=list(dict.fromkeys(sources)),
                           usage=total, cost_usd=spent, error=error, searched=searched, model=model)

    async def probe(self, model: str, feature: str) -> tuple[bool, bool]:
        # Claude supports server web search together with client tools on current models.
        return True, False


