"""Agent tests: the manifest validates and the focus file has every asset section.
Real agents also get a mock run per asset type and a prompt-render test (P3)."""
from pathlib import Path

import yaml

from core.contracts import AgentManifest
from core.registry import focus_sections

HERE = Path(__file__).parents[1]


def test_manifest_and_focus_sections():
    m = AgentManifest.model_validate(yaml.safe_load((HERE / "agent.yaml").read_text(encoding="utf-8")))
    sections = focus_sections((HERE / "focus" / f"{m.focus}.md").read_text(encoding="utf-8"))
    assert {"stock", "crypto", "gold"} <= set(sections)
    assert m.tools_for("gold") == ["get_price_history", "get_indicators"]
