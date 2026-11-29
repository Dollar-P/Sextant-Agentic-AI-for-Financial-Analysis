"""Offline test for the source template (record a fixture for real sources; live tests use @pytest.mark.live)."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

from core.registry import import_plugin_file

tool = import_plugin_file(Path(__file__).parents[1] / "tool.py")


def test_returns_data_with_provenance_and_old_envelope():
    res = asyncio.run(tool.run({"ticker": "NVDA", "limit": 20}, None))
    assert res.ok and res.data == {"ticker": "NVDA", "value": 1234.57}
    assert res.provenance.source_id == "example"
    env = res.envelope(datetime.now(timezone.utc))
    assert set(env) == {"as_of", "data"} and env["data"]["value"] == 1234.57


def test_error_is_a_value_not_an_exception():
    res = asyncio.run(tool.run({}, None))              # missing ticker → KeyError inside run()
    assert not res.ok and res.error.startswith("KeyError")
    env = res.envelope(datetime.now(timezone.utc))
    assert env["data"] is None and "as_of" in env and env["error"]
