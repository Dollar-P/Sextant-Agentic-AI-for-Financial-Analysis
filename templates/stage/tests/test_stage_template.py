import asyncio
from pathlib import Path
from types import SimpleNamespace

from core.registry import import_plugin_file

stage = import_plugin_file(Path(__file__).parents[1] / "stage.py")


def test_writes_its_declared_slot():
    ctx = SimpleNamespace(slots={})
    asyncio.run(stage.run(ctx, {"message": "hi"}))
    assert ctx.slots == {"notes": ["hi"]}
