"""Import Funny Oracle predictions (data/oracle.db) as legacy runs (MIGRATION D10).

    python -m evaluation.legacy D:\\funny-price-prediction-project\\data\\oracle.db

- The old DB is opened read-only and immutable; nothing is written to it.
- Every prediction goes into one experiment, `legacy-funny-oracle`, tagged `legacy`, so it is excluded from every
  headline statistic (core.store.headline_filter). It is kept for display and on-demand analysis.
- Each prediction's Monte Carlo forecast becomes the run's primary forecast `funny_oracle_mc`, with its reports
  and aggregates.
- Already-evaluated predictions get evaluation rows with the stored actual price. Pending ones are evaluated
  normally by evaluation.evaluator once due.
- Idempotent: runs already imported are skipped.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from core import experiments
from core.store import connect

LEGACY_CONFIG = {"legacy": "funny-oracle", "note": "imported Funny Oracle predictions (MIGRATION D10)"}


def legacy_experiment_id() -> int:
    return experiments.get_or_create(LEGACY_CONFIG, note="legacy-funny-oracle")


def import_legacy(old_db: str | Path) -> dict:
    from evaluation.evaluator import write_evaluations

    src = sqlite3.connect(f"file:{Path(old_db).as_posix()}?mode=ro&immutable=1", uri=True)
    src.row_factory = sqlite3.Row
    rows = src.execute("SELECT * FROM predictions ORDER BY id").fetchall()
    src.close()
    exp = legacy_experiment_id()
    imported = skipped = evaluated = 0
    with connect() as conn:
        have = {r[0] for r in conn.execute("SELECT run_id FROM runs")}
    for r in rows:
        p = json.loads(r["prediction_json"] or "{}")
        run_id = f"legacy-{r['run_id'] or r['id']}"
        if run_id in have or not p.get("forecast"):
            skipped += 1
            continue
        f, v = p["forecast"], p.get("verdict") or {}
        models = p.get("models") or {"analyst": r["analyst_model"], "judge": r["judge_model"]}
        tags = ["legacy", f"prompt:{p.get('prompt_version', 'v1')}", f"source:{r['source']}"]
        with connect() as conn:
            conn.execute(
                "INSERT INTO runs (run_id, experiment_id, created_at, ticker, asset_type, mode, horizon, target_time,"
                " pipeline_id, status, as_of, degraded_json, search_mode, models_json, think_preset, tags_json,"
                " elapsed_s, cost_usd, cost_actual_usd, source, run_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, exp, r["created_at"], r["ticker"], r["asset_type"], r["mode"], r["horizon"], r["target_time"],
                 f"funny_oracle_{p.get('prompt_version', 'v1')}", "done", p.get("as_of"),
                 json.dumps(p.get("degraded") or []), p.get("search_mode"), json.dumps(models), p.get("think_preset"),
                 json.dumps(tags), p.get("elapsed_s"), r["cost_usd"], r["cost_actual_usd"], f"legacy:{r['source']}",
                 json.dumps({"weights": p.get("weights") or {}, "verdict": v, "debate": p.get("debate") or [],
                             "news": p.get("news"), "legacy_prediction_id": r["id"]})))
            conn.executemany(
                "INSERT INTO agent_reports (run_id, agent, agent_version, prompt_id, model, score, confidence,"
                " report_json, flags_json, error) VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(run_id, a["agent"], "funny-oracle", f"funny_oracle/{p.get('prompt_version', 'v1')}",
                  models.get("analyst"), a.get("score"), a.get("confidence"), json.dumps(a), "[]", a.get("error"))
                 for a in p.get("reports") or []])
            conn.execute("INSERT INTO aggregates (run_id, stage, plugin, s_raw, s_final, adjustment, confidence,"
                         " detail_json) VALUES (?,?,?,?,?,?,?,?)",
                         (run_id, "judge", "funny_oracle", p.get("s_raw"), p.get("s_final"), v.get("adjustment", 0.0),
                          p.get("confidence"), json.dumps({"verdict": v, "debate": p.get("debate") or []})))
            conn.execute("INSERT INTO forecasts (run_id, forecaster, version, is_primary, price_now, p10, p50, p90,"
                         " prob_up, sigma_per_step, steps, step_label, fan_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (run_id, "funny_oracle_mc", "funny-oracle", 1, f["price_now"], f["p10"], f["p50"], f["p90"],
                          f["prob_up"], f["sigma_per_step"], f["steps"], f["step_label"], json.dumps(f.get("fan") or {})))
        imported += 1
        if r["actual_price"] is not None:
            from datetime import datetime

            write_evaluations(run_id, float(r["actual_price"]),
                              datetime.fromisoformat(r["evaluated_at"]) if r["evaluated_at"] else None)
            evaluated += 1
    return {"experiment_id": exp, "imported": imported, "skipped": skipped, "evaluated": evaluated,
            "pending": imported - evaluated}


if __name__ == "__main__":
    print(json.dumps(import_legacy(sys.argv[1]), indent=1))
