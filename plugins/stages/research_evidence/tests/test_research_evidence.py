import asyncio
from types import SimpleNamespace

from core.registry import default_registry


def test_no_fetch_for_legacy():
    plugin = default_registry().get("stage", "research_evidence")
    asyncio.run(plugin.module.run(SimpleNamespace(data_domains=()), {}))
