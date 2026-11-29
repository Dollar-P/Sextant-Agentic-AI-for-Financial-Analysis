"""Gemini provider (google-genai), ported unchanged from Funny Oracle core/llm.py::GeminiBackend: manual tool
loop, Google Search grounding (server-side tool invocations when mixed with functions), thinking_level, retry
with backoff on 429/5xx, search-query accounting, in-conversation JSON fix-up, then JSON-mode conversion."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import os
import re
import threading
from typing import Any

from pydantic import BaseModel, ValidationError

from core.contracts import STRICT_SCHEMAS, ToolCall
from core.cost import Usage
from core.llm import settings as S
from core.llm.gateway import (FINAL_NUDGE, FORMAT_SYSTEM, AgentResult, ExecutionStopped, _semaphore, exec_tool, fix_json_prompt,
                              parse_output, strict_schema)

log = logging.getLogger(__name__)

class GeminiBackend:
    RETRY_CODES = {429, 500, 502, 503, 504}

    def __init__(self, llm, client: Any = None):
        self.llm = llm
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from google import genai

            key = (os.environ.get("GEMINI_API_KEY") or "").strip()
            if not key:
                raise RuntimeError("GEMINI_API_KEY is not set in .env")
            if self.llm.before_call:
                from google.genai.types import HttpOptions, HttpRetryOptions

                self._client = genai.Client(api_key=key, http_options=HttpOptions(
                    timeout=120_000, retry_options=HttpRetryOptions(attempts=1)))
            else:
                self._client = genai.Client(api_key=key)
        return self._client

    async def _generate(self, model: str, contents, cfg, agent: str, *, operation: str = "generation"):
        from google.genai import errors

        if not self.llm.before_call:
            self.llm.guard.check_call()
        if self.llm.temperature is not None and getattr(cfg, "temperature", None) is None:
            cfg.temperature = self.llm.temperature
        def account(resp, started):
            usage = self._usage(resp, model)
            chunks = [ch for cand in (getattr(resp, "candidates", None) or [])
                      for ch in (getattr(getattr(cand, "grounding_metadata", None), "grounding_chunks", None) or [])]
            charge = self.llm._account(usage, agent, started=started, operation=operation,
                                       search_enabled=any(getattr(tool, "google_search", None) is not None
                                                          for tool in (cfg.tools or [])),
                                       reported_search_queries=len(self._search_queries(resp, infer=False)),
                                       returned_sources=sum(bool(getattr(getattr(ch, "web", None), "uri", None))
                                                            for ch in chunks))
            return usage, charge

        if self.llm.before_call:
            async with _semaphore():
                self.llm.before_call()
                accounted = False
                try:
                    started = time.perf_counter()
                    resp = await self.client.aio.models.generate_content(model=model, contents=contents, config=cfg)
                    usage, charge = account(resp, started)
                    accounted = getattr(resp, "usage_metadata", None) is not None
                    if not accounted:
                        raise ExecutionStopped("billing_uncertain")
                    return resp, usage, charge
                except errors.APIError as exc:
                    if exc.code in {400, 401, 403, 404, 429}:
                        accounted = True  # explicit rejection, no inference response
                        if exc.code == 400:
                            raise  # supports() can try a smaller capability set
                        raise ExecutionStopped("provider_unavailable") from exc
                    raise ExecutionStopped("billing_uncertain") from exc
                except ExecutionStopped:
                    raise
                except Exception as exc:
                    raise ExecutionStopped("billing_uncertain") from exc
                finally:
                    self.llm.after_call(accounted)
        delay = 2.0
        for attempt in range(4):
            try:
                async with _semaphore():
                    started = time.perf_counter()
                    resp = await self.client.aio.models.generate_content(model=model, contents=contents, config=cfg)
                break
            except errors.APIError as e:
                if getattr(e, "code", None) in self.RETRY_CODES and attempt < 3:
                    log.warning("gemini %s (attempt %d) — backing off %.0fs", e.code, attempt + 1, delay)
                    await asyncio.sleep(delay)
                    delay *= 2
                    continue
                raise
        u, c = account(resp, started)
        return resp, u, c

    @staticmethod
    def _search_queries(resp, *, infer: bool = True) -> list[str]:
        """Search queries run server-side in this response.

        With include_server_side_tool_invocations the calls arrive as `tool_call` parts
        (tool_type GOOGLE_SEARCH_WEB); otherwise only grounding_metadata has them.
        """
        from_parts: list[str] = []
        from_meta: list[str] = []
        for cand in getattr(resp, "candidates", None) or []:
            for part in (cand.content.parts if cand.content and cand.content.parts else []):
                tc = getattr(part, "tool_call", None)
                if tc is not None and "SEARCH" in str(tc.tool_type or ""):
                    qs = (tc.args or {}).get("queries") or (["(search)"] if infer else [])
                    from_parts += [str(q) for q in qs]
            gm = getattr(cand, "grounding_metadata", None)
            if gm is not None:
                from_meta += list(gm.web_search_queries or []) or (["(search)"] if infer and gm.grounding_chunks else [])
        return from_parts if len(from_parts) >= len(from_meta) else from_meta

    @staticmethod
    def _text(resp) -> str:
        """Concatenate non-thought text parts (avoids the SDK's mixed-parts warning)."""
        cand = (getattr(resp, "candidates", None) or [None])[0]
        if cand is None or cand.content is None or not cand.content.parts:
            return ""
        return "".join(p.text for p in cand.content.parts if p.text and not p.thought)

    @classmethod
    def _usage(cls, resp, model: str) -> Usage:
        m = getattr(resp, "usage_metadata", None)
        searches = len(cls._search_queries(resp))
        if m is None:
            return Usage(model, search_calls=searches)
        return Usage(
            model=model,
            input_tokens=(m.prompt_token_count or 0) + (m.tool_use_prompt_token_count or 0),
            output_tokens=m.candidates_token_count or 0,
            thinking_tokens=m.thoughts_token_count or 0,
            search_calls=searches,
            cached_input_tokens=getattr(m, "cached_content_token_count", None),
        )

    @staticmethod
    def _thinking(level: str):
        from google.genai import types

        return types.ThinkingConfig(thinking_level=level.upper()) if level else None

    async def run(self, *, agent, system, user, schema, model, specs, executor, enable_search, max_turns,
                  thinking) -> AgentResult:
        from google.genai import types

        tool_objs = []
        if specs:
            tool_objs.append(types.Tool(function_declarations=[
                types.FunctionDeclaration(name=s.name, description=s.description[:1000],
                                          parameters_json_schema=s.input_schema)
                for s in specs
            ]))
        if enable_search:
            tool_objs.append(types.Tool(google_search=types.GoogleSearch()))
        allowed = {s.name for s in specs}

        def cfg(final: bool = False):
            kw: dict[str, Any] = dict(
                system_instruction=system,
                thinking_config=self._thinking(thinking),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )
            if tool_objs:
                kw["tools"] = tool_objs
                tc: dict[str, Any] = {}
                if enable_search and specs:
                    # required by the API to mix built-in Search with function calling
                    tc["include_server_side_tool_invocations"] = True
                if final and specs:
                    tc["function_calling_config"] = types.FunctionCallingConfig(mode="NONE")
                if tc:
                    kw["tool_config"] = types.ToolConfig(**tc)
            return types.GenerateContentConfig(**kw)

        contents: list = [types.Content(role="user", parts=[types.Part(text=user)])]
        total = Usage(model)
        spent = 0.0
        trace: list[ToolCall] = []
        sources: list[str] = []
        text = ""
        searched = False

        for turn in range(max_turns + 1):
            final = turn == max_turns
            resp, u, c = await self._generate(model, contents, cfg(final), agent)
            total, spent = total + u, spent + c
            cand = (resp.candidates or [None])[0]
            gm = getattr(cand, "grounding_metadata", None) if cand else None
            queries = self._search_queries(resp)
            if queries:
                searched = True
                for q in queries:
                    await self.llm.events.emit("search", agent=agent, query=q)
                trace.append(ToolCall(tool="google_search", args={"queries": queries},
                                      result_bytes=len(gm.grounding_chunks or []) if gm else 0))
            if gm is not None:
                for ch in gm.grounding_chunks or []:
                    web = getattr(ch, "web", None)
                    if web is not None and web.uri:
                        sources.append(f"{web.title or 'web'} | {web.uri}")
            calls = resp.function_calls or []
            if cand is not None and cand.content is not None:
                contents.append(cand.content)  # keeps thought signatures for the next turn
            if not calls or final:
                text = self._text(resp)
                break
            results = await asyncio.gather(*(
                exec_tool(executor, fc.name, dict(fc.args or {}), allowed) for fc in calls
            ))
            parts = []
            for fc, (data, tc) in zip(calls, results):
                trace.append(tc)
                parts.append(types.Part(function_response=types.FunctionResponse(
                    id=fc.id, name=fc.name, response=data if isinstance(data, dict) else {"result": data})))
            if turn == max_turns - 1:
                parts.append(types.Part(text=FINAL_NUDGE))
            contents.append(types.Content(role="user", parts=parts))

        output, error = None, None
        try:
            output = parse_output(text, schema)
        except (ValueError, ValidationError) as e:
            log.warning("agent %s: output not valid JSON (%s); asking it to fix in-conversation. text=%r",
                        agent, str(e)[:200], text[:600])
            # 1) same conversation: the model still has its tool results, so it can't drift into filler
            contents.append(types.Content(role="user", parts=[types.Part(text=fix_json_prompt(e))]))
            resp, u, c = await self._generate(model, contents, cfg(final=True), agent, operation="repair")
            total, spent = total + u, spent + c
            fixed = self._text(resp)
            try:
                output = parse_output(fixed, schema)
            except (ValueError, ValidationError) as e2:
                # 2) last resort: JSON-mode conversion of the text alone — never on empty text
                source_text = fixed if len(fixed) > len(text) else text
                if len(source_text.strip()) < 40:
                    error = f"no usable output after JSON fix-up: {e2}"[:300]
                else:
                    log.warning("agent %s: fix-up still invalid; JSON-mode conversion", agent)
                    fcfg = types.GenerateContentConfig(
                        system_instruction=FORMAT_SYSTEM, response_mime_type="application/json",
                        response_json_schema=strict_schema(schema), thinking_config=self._thinking("low"))
                    resp, u, c = await self._generate(
                        model, [types.Content(role="user", parts=[types.Part(text=source_text)])], fcfg, agent,
                        operation="repair")
                    total, spent = total + u, spent + c
                    try:
                        output = parse_output(self._text(resp), schema)
                    except (ValueError, ValidationError) as e3:
                        error = f"invalid JSON output after retry: {e3}"[:300]

        return AgentResult(output=output, text=text, trace=trace, sources=list(dict.fromkeys(sources)),
                           usage=total, cost_usd=spent, error=error, searched=searched, model=model)

    _exec = staticmethod(exec_tool)

    async def probe(self, model: str, feature: str) -> tuple[bool, bool]:
        """Cheap request with the tool combination; a 400 means unsupported."""
        from google.genai import errors, types

        tools = [types.Tool(google_search=types.GoogleSearch())]
        if feature == "search+functions":
            tools.append(types.Tool(function_declarations=[types.FunctionDeclaration(
                name="ping", description="Returns pong. Not needed for this request.",
                parameters_json_schema={"type": "object", "properties": {}})]))
        cfg = types.GenerateContentConfig(
            tools=tools, thinking_config=self._thinking("low"),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(include_server_side_tool_invocations=True)
            if feature == "search+functions" else None,
        )
        try:
            await self._generate(model, "Reply with the single word OK. Do not search or call tools.", cfg, "probe",
                                 operation="probe")
            return True, True
        except errors.APIError as e:
            if getattr(e, "code", None) == 400:
                log.warning("model %s does not support %s: %s", model, feature, str(e)[:200])
                return False, True
            return False, False


