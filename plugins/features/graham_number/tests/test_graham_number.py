"""Graham number: hand-computed values, and the end-to-end extensibility test (MIGRATION P3): added with a feature
plugin, a method card, the valuation agent.yaml and a new focus version, with zero changes under core/."""
from __future__ import annotations

import json
import math
from pathlib import Path

import anyio
import pytest

from core.contracts import AlgoInputs
from core.registry import default_registry, import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    # price 100, P/E 20 → EPS 5; P/B 4 → BVPS 25; √(22.5·5·25) = √2812.5 = 53.033; margin −46.97 %
    v = algo.compute(AlgoInputs(payloads={"get_fundamentals": {"price": 100.0, "pe_trailing": 20.0,
                                                               "price_to_book": 4.0}}), {"multiplier": 22.5}).values
    assert v["eps"] == 5.0 and v["bvps"] == 25.0
    assert v["graham_number"] == pytest.approx(math.sqrt(2812.5), abs=0.005) and v["graham_label"] == "above_graham"
    assert v["margin_of_safety_pct"] == pytest.approx((math.sqrt(2812.5) / 100 - 1) * 100, abs=0.005)


def test_losses_or_negative_book_are_na():
    for f in ({"price": 10, "pe_trailing": -5, "price_to_book": 1}, {"price": 10, "pe_trailing": 5, "price_to_book": -1},
              {"price": 10}):
        assert algo.compute(AlgoInputs(payloads={"get_fundamentals": f}), {"multiplier": 22.5}).values["graham_label"] == "n/a"


def _run_capturing_prompts(monkeypatch, ticker="NVDA"):
    from core.llm.mock import MockBackend
    from core.pipeline import run_pipeline

    seen: dict[str, dict] = {}
    orig = MockBackend.run

    async def spy(self, **kw):
        seen[kw["agent"]] = {"system": kw["system"], "user": kw["user"]}
        return await orig(self, **kw)

    monkeypatch.setattr(MockBackend, "run", spy)
    ctx = anyio.run(lambda: run_pipeline("swing_default", ticker, "1M", provider="mock", seed=3))
    return ctx, seen


def test_disabled_by_default_and_inert(fresh_db, monkeypatch):
    reg = default_registry()
    assert reg.get("feature", "graham_number").enabled is False and "graham" in reg.methods
    ctx, seen = _run_capturing_prompts(monkeypatch)
    assert "graham_number" not in (ctx.features.results if ctx.features else {})
    assert "Graham number (defensive-investor screen)" not in seen["valuation"]["system"]
    assert "graham_number." not in seen["valuation"]["user"]


def test_graham_end_to_end_when_enabled(fresh_db, monkeypatch):
    reg = default_registry()
    p = reg.get("feature", "graham_number")
    monkeypatch.setattr(p, "manifest", p.manifest.model_copy(update={"enabled": True}))
    ctx, seen = _run_capturing_prompts(monkeypatch)
    # the method card is injected into the valuation system prompt, the numbers into its user prompt
    assert "Method: Graham number (defensive-investor screen)" in seen["valuation"]["system"]
    assert "- graham_number.graham_number = " in seen["valuation"]["user"]
    assert "Graham" not in seen["technical"]["system"]                         # applies to valuation only
    # computed from the recorded NVDA fundamentals, with the snapshot it came from
    res = ctx.features.results["graham_number"]
    f = next(r.envelope for r in ctx.executor.results if r.name == "get_fundamentals")["data"]
    expected = math.sqrt(22.5 * (f["price"] / f["pe_trailing"]) * (f["price"] / f["price_to_book"]))
    assert res.values["graham_number"] == pytest.approx(expected, abs=0.01) and res.snapshot_ids
    from core.store import connect

    with connect() as conn:
        rows = {r["name"]: r["value_num"] for r in conn.execute(
            "SELECT name, value_num FROM features WHERE run_id = ? AND plugin = 'graham_number'", (ctx.run_id,))}
        cfg = json.loads(conn.execute("SELECT config_json FROM experiments WHERE id = ?",
                                      (ctx.experiment_id,)).fetchone()[0])
    assert rows["graham_number"] == pytest.approx(expected, abs=0.01)
    assert {"kind": "feature", "id": "graham_number", "version": "1.0.0", "params": {"multiplier": 22.5}} in cfg["plugins"]
    val = next(r for r in ctx.reports if r.agent == "valuation")
    assert val.ok and val.agent_version == reg.get("agent", "valuation").version and val.prompt_id == "analyst@v2+valuation/focus@v4"
