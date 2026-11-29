"""LLM layer: gateway (agent loop, JSON helpers), providers (gemini, claude, openai_compat), mock.

Names are re-exported lazily so `core.cost` can import `core.llm.settings` without an import cycle."""
from __future__ import annotations

_EXPORTS = {
    "LLM": "core.llm.gateway", "AgentResult": "core.llm.gateway", "ToolExecutor": "core.llm.gateway",
    "extract_json": "core.llm.gateway", "parse_output": "core.llm.gateway", "strict_schema": "core.llm.gateway",
    "fix_json_prompt": "core.llm.gateway", "split_reasoning": "core.llm.providers.openai_compat",
    "validation_problems": "core.llm.providers.openai_compat",
}


def __getattr__(name):
    if name in _EXPORTS:
        import importlib

        return getattr(importlib.import_module(_EXPORTS[name]), name)
    raise AttributeError(name)
