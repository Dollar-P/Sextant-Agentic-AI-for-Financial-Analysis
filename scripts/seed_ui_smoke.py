"""Seed the isolated copy made by ui_smoke.py. Uses fixture transport and the scripted mock."""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from pathlib import Path


def legacy() -> None:
    from evaluation.legacy import import_legacy

    old = Path("data/mock-oracle.db")
    prediction = {"forecast": {"price_now": 140, "p10": 125, "p50": 143, "p90": 164, "prob_up": 0.54,
                               "sigma_per_step": 0.02, "steps": 21, "step_label": "1d"},
                  "reports": [{"agent": "technical", "score": 0.2, "confidence": 0.55,
                               "reasoning": "The imported technical note favored a modest recovery. Only the summary survived the import."}]}
    with sqlite3.connect(old) as conn:
        conn.execute("CREATE TABLE predictions (id INTEGER, run_id TEXT, created_at TEXT, ticker TEXT, asset_type TEXT,"
                     " mode TEXT, horizon TEXT, target_time TEXT, source TEXT, prediction_json TEXT, analyst_model TEXT,"
                     " judge_model TEXT, cost_usd REAL, cost_actual_usd REAL, actual_price REAL, evaluated_at TEXT)")
        conn.execute("INSERT INTO predictions VALUES (1, 'r1-review', '2026-10-20T20:00:00+00:00',"
                     " 'NVDA', 'stock', 'swing', '1M', '2026-11-19T20:00:00+00:00', 'fixture', ?, NULL, NULL,"
                     " NULL, NULL, 141, '2026-11-21T20:00:00+00:00')", (json.dumps(prediction),))
    import_legacy(old)


async def seed() -> None:
    from core.pipeline import run_pipeline
    from core.store import connect
    from evaluation.evaluator import write_evaluations

    for run_id, pipeline, ticker, horizon in (
        ("r1-swing", "swing_default", "NVDA", "1M"),
        ("r1-scalp", "scalp_default", "BTC-USD", "15m"),
        ("r1-partial", "swing_default", "NVDA", "1W"),
    ):
        await run_pipeline(pipeline, ticker, horizon, provider="mock", seed=7, run_id=run_id, source="fixture")
    sample = await run_pipeline("swing_default", "NVDA", "1W", provider="mock", seed=7, temperature=0.17,
                                run_id="r4-evaluation-sample", source="fixture")
    write_evaluations(sample.run_id, 146.0)
    with connect() as conn:
        conn.execute("UPDATE runs SET tags_json='[]' WHERE run_id=?", (sample.run_id,))
        conn.execute("UPDATE experiments SET note='Illustrative evaluation sample' WHERE id=?", (sample.experiment_id,))
        row = conn.execute("SELECT run_json FROM runs WHERE run_id = 'r1-swing'").fetchone()
        saved = json.loads(row[0])
        saved["verdict"].update(
            headline="Wide uncertainty outweighs a slight downside tilt",
            summary="The sample committee leans slightly lower. Support leaves room for a recovery, and the differences across analysts make the direction sensitive to new evidence.",
            thesis="Valuation and sentiment weigh on the central estimate, while business and macro analysts see room for gains. The simulated range is wider than the small directional tilt warrants trading on.",
            key_risks=["A weaker market could accelerate a move below support.", "A recovery in price and breadth could outweigh the valuation concern."],
            invalidation="A sustained move above the nearest resistance would challenge the downside thesis.",
            catalysts=[{"date": "2026-12-10", "event": "Illustrative earnings update", "impact": "high"}],
        )
        for turn, argument, opponent in zip(saved["debate"], (
            "The technical evidence leaves room for a recovery if the current support level holds.",
            "The bull case depends on support holding. A lower valuation multiple could outweigh the technical signal.",
            "The valuation objection is material. A modest directional tilt better reflects the risk than a high-conviction call.",
        ), ("", "Support can provide a floor for a recovery.", "Valuation can overwhelm momentum.")):
            turn.update(argument=argument, strongest_opponent_point=opponent)
        conn.execute("UPDATE runs SET run_json = ? WHERE run_id = 'r1-swing'", (json.dumps(saved),))
        conn.execute("UPDATE aggregates SET detail_json = ? WHERE run_id = 'r1-swing' AND stage = 'judge'",
                     (json.dumps({"verdict": saved["verdict"], "debate": saved["debate"]}),))
        row = conn.execute("SELECT report_json FROM agent_reports WHERE run_id = 'r1-swing' AND agent = 'technical'").fetchone()
        report = json.loads(row[0])
        report.update(reasoning="The fixture bars provide price and momentum context for a modest directional view. Support and resistance give levels to monitor if price moves against the trend.")
        conn.execute("UPDATE agent_reports SET report_json = ? WHERE run_id = 'r1-swing' AND agent = 'technical'",
                     (json.dumps(report),))
        conn.execute("UPDATE agent_reports SET error = 'Fixture analyst timeout' WHERE run_id = 'r1-partial' AND agent = 'valuation'")
        conn.execute("DELETE FROM agent_reports WHERE run_id = 'r1-partial' AND agent = 'macro'")
        conn.execute("DELETE FROM snapshots WHERE run_id = 'r1-partial' AND tool = 'price_and_sigma'")
    legacy()


if __name__ == "__main__":
    if Path(os.environ.get("SEXTANT_FIXTURES", ".")).resolve() != Path("tests/fixtures/sources").resolve() or not os.environ.get("SEXTANT_DB"):
        raise SystemExit("Run through scripts/ui_smoke.py with its isolated fixture configuration.")
    asyncio.run(seed())
