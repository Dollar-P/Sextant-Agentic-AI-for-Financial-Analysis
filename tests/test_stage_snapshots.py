"""ctx.snapshot (generic stage snapshots): price_now and sigma get provenance; forecasts stay identical."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import anyio

from core.pipeline import run_pipeline
from core.store import connect
from core.tools import load_snapshots

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def test_forecasts_equal_the_golden_recorded_before_stage_snapshots(fresh_db):
    """tests/fixtures/golden/mock_forecasts.json was recorded by scripts/golden_mock_forecasts.py before
    ctx.snapshot existed: same seed + same fixtures → identical primary and baseline forecasts."""
    import golden_mock_forecasts as g

    golden = json.loads(g.OUT.read_text(encoding="utf-8"))
    assert g.run_cases() == golden


def test_price_and_sigma_snapshot_has_provenance(fresh_db):
    ctx = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", provider="mock", seed=11))
    sid = ctx.stage_snapshots["price_and_sigma"]
    snap = next(s for s in load_snapshots(ctx.run_id, "price_and_sigma"))
    assert snap["id"] == sid and snap["source_id"] == "yfinance" and snap["point_in_time"] == 1
    assert snap["url"].endswith("/NVDA/history") and snap["as_of"]
    d = snap["data"]["data"]
    primary = next(v[0] for v in ctx.forecasts.values() if v[1])
    assert d["price_now"] == ctx.price_now == primary.price_now
    assert d["sigma_per_step"] == ctx.sigma == primary.sigma_per_step
    assert d["interval"] == "1d" and d["bars"] == len(ctx.bars)
    with connect() as conn:
        rj = json.loads(conn.execute("SELECT run_json FROM runs WHERE run_id = ?", (ctx.run_id,)).fetchone()[0])
    assert rj["stage_snapshots"] == {"price_and_sigma": sid}


def test_unsaved_run_writes_no_stage_snapshot(fresh_db):
    ctx = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", provider="mock", seed=11, save=False))
    assert ctx.stage_snapshots == {} and load_snapshots(ctx.run_id, "price_and_sigma") == []
