"""Shared pytest fixtures for tests/, plugins/ and templates/.

- Every session uses a throwaway SQLite DB (Funny Oracle tests/conftest.py pattern); `fresh_db` gives one per test.
- Every test runs on the recorded-fixture transport, so no test touches the network through core.data (live
  tests are marked `live` and deselected by default).
- `call(tool, **args)` runs a source plugin through the core runner and returns the LLM-facing envelope.
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "tests" / "fixtures" / "sources"


@pytest.fixture(scope="session", autouse=True)
def _isolated_db(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "test.db"
    old = os.environ.get("SEXTANT_DB")
    os.environ["SEXTANT_DB"] = str(db)
    yield db
    if old is None:
        os.environ.pop("SEXTANT_DB", None)
    else:
        os.environ["SEXTANT_DB"] = old


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    """Per-test empty DB (also an empty cache)."""
    db = tmp_path / "fresh.db"
    monkeypatch.setenv("SEXTANT_DB", str(db))
    yield db


@pytest.fixture(autouse=True)
def _offline_transport(request, monkeypatch):
    if request.node.get_closest_marker("live"):
        yield None
        return
    import core.data as data
    from core.data.fixture_transport import FixtureTransport

    monkeypatch.delenv("FRED_API_KEY", raising=False)     # fixtures are the key-free public CSV
    t = FixtureTransport(FIXTURES)
    old = data.set_transport(t)
    yield t
    data.set_transport(old)


@pytest.fixture()
def call(fresh_db):
    """call(tool_name, **args) → envelope; call.full(...) → (envelope, SourceResult, ToolCall)."""
    from core.registry import default_registry
    from core.sources import SourceContext, run_source

    reg = default_registry()
    ctx = SourceContext()

    def plugin(tool: str):
        for p in reg.plugins["source"].values():
            if p.manifest.tool_name == tool:
                return p
        raise KeyError(tool)

    def full(tool: str, **args):
        return asyncio.run(run_source(plugin(tool), args, ctx))

    def env(tool: str, **args):
        return full(tool, **args)[0]

    env.full = full
    env.ctx = ctx
    return env
