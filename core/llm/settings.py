"""LLM settings: machine-specific values from the environment (.env), everything else from config/models.yaml.

Read at call time, not import time, so tests can use monkeypatch.setenv and a changed .env needs no reload.
Defaults equal Funny Oracle config.py. The LM Studio host comes only from LOCAL_BASE_URL; no host is hard-coded
except the localhost default.
"""
from __future__ import annotations

import os
from functools import lru_cache

MAX_AGENT_TURNS = 8
THINK_PRESETS = ("quick", "deep")
LOCAL_PREFIX = "local:"

_LOCAL_DEFAULTS = {
    "LOCAL_BASE_URL": "http://localhost:1234/v1",
    "LOCAL_MODEL": "prism-ml/bonsai-27b",
    "LOCAL_CONCURRENCY": "1",
    "LOCAL_TIMEOUT_S": "240",
    "LOCAL_MAX_TURNS": "4",
    "LOCAL_THINK_PRESET": "quick",
    "LOCAL_MAX_TOKENS_THINK": "4000",
    "LOCAL_MAX_TOKENS_FAST": "1000",
    "LOCAL_VALIDATION_RETRIES": "2",
}


def local(name: str) -> str:
    return (os.environ.get(name) or _LOCAL_DEFAULTS[name]).strip()


def local_int(name: str) -> int:
    return int(float(local(name)))


def local_float(name: str) -> float:
    return float(local(name))


def local_base_url() -> str:
    return local("LOCAL_BASE_URL").rstrip("/")


def local_model_id(model: str) -> str:
    """'local:prism-ml/bonsai-27b' → 'prism-ml/bonsai-27b' (the id LM Studio expects)."""
    return model[len(LOCAL_PREFIX):] if model.startswith(LOCAL_PREFIX) else model


@lru_cache(maxsize=1)
def _models():
    from core.config import load_models

    return load_models()


def models():
    return _models()


def reload() -> None:
    _models.cache_clear()


def default_provider() -> str:
    return models().default_provider


def cloud_concurrency() -> int:
    return int(models().concurrency["cloud"])


def thinking(role: str) -> str:
    return models().thinking[role]  # type: ignore[index]


def search_enabled() -> bool:
    return models().search.enabled


def claude_search_tool() -> dict:
    s = models().search
    return {"type": s.claude_web_search_tool, "name": "web_search", "max_uses": s.claude_web_search_max_uses}
