"""Evaluation report per the pre-registered plan docs/evaluation_plan_v2.md (v2 replaced v1 before any result):
- **confirmatory**: 15 cells (pooled across assets per horizon; scalp per asset type), primary vs random_walk only,
  at alpha/15, with the verdict on the first 30 scheduled non-overlapping forecasts; until then "interim — no verdict";
- **exploratory**: every experiment x mode x horizon x asset cell, all forecasters and baselines, no verdict;
- **smoke tests**: runs tagged `smoke`, listed with their own outcomes, no verdict. Ported in spirit from Funny Oracle evaluation/report.py (forecast-quality sections
only; trading sections dropped).

Every number comes from the metric plugins or core.stats, with n, a CI where defined, and the small-sample label.
Headline runs only (core.store.headline_filter): no mock, no legacy. The excluded counts are reported.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs
from core.registry import default_registry
from core.store import MissingDatabase, connect
from evaluation import ablation
from evaluation.evaluator import evaluated_forecasts

PLAN_VERSION = "docs/evaluation_plan_v2.md (v2.1)"
CONFIRMATORY_K = 15
FIRST_N = 30
SCALP_HORIZONS = ("15m", "1h", "4h")
METRICS = ("hit_rate", "brier", "log_loss", "pinball", "band_coverage", "mape", "reliability")


def _settings():
    from core.config import load_settings

    return load_settings()


def _metric(mid: str, rows: list[dict], n_boot: int, min_n: int) -> dict:
    p = default_registry().get("metric", mid)
    prm = {**p.manifest.default_params(), "min_n": min_n}
    if "n_boot" in prm:
        prm["n_boot"] = n_boot
    out = p.module.compute(AlgoInputs(forecasts=rows), prm)
    return {**(out.metric or {}), **({"detail": out.values} if out.values else {})}


def _up(r: dict) -> float:
    return 1.0 if r["actual_price"] > r["price_now"] else 0.0


def compare(primary: list[dict], baseline: list[dict] | None, n_boot: int, min_n: int, alpha: float = 0.05,
            k: int = 1, role: str = "confirmatory", first_n: int | None = None) -> dict:
    """Paired Brier difference on non-overlapping primary forecasts; baseline=None → coin flip (0.25).
    role "confirmatory" gives a verdict (with alpha/k); "secondary" / "exploratory" give numbers only.
    first_n: use only the first N non-overlapping forecasts in time order (plan v2 §2: fixed sample, no peeking)."""
    keep = sorted(S.non_overlapping([(i, r["ticker"], r["created_at"], r["target_time"]) for i, r in enumerate(primary)]),
                  key=lambda i: (str(primary[i]["created_at"]), i))
    if first_n is not None:
        keep = keep[:first_n]
    prim = [primary[i] for i in keep]
    by_run = {r["run_id"]: r for r in (baseline or [])}
    pairs = [(r, by_run.get(r["run_id"])) for r in prim]
    pairs = [(a, b) for a, b in pairs if baseline is None or b is not None]
    n = len(pairs)
    a = np.array([(x["prob_up"] - _up(x)) ** 2 for x, _ in pairs])
    b = np.array([0.25 if y is None else (y["prob_up"] - _up(y)) ** 2 for x, y in pairs])
    out: dict[str, Any] = {"n": n, "n_boot": n_boot, "role": role}
    if role != "confirmatory":
        if n < 2:
            return {**out, "verdict": None, "label": f"{role} — no verdict", "diff": float(np.mean(a - b)) if n else None}
        est, lo, hi = S.bootstrap_diff(a, b, np.mean, n_boot=n_boot, seed=0, alpha=alpha)
        return {**out, "diff": est, "lo": lo, "hi": hi, "verdict": None, "label": f"{role} — no verdict"}
    if n < min_n:
        return {**out, "verdict": "interim — no verdict", "label": f"interim: {n} of {min_n}",
                "diff": float(np.mean(a - b)) if n else None}
    est, lo, hi = S.bootstrap_diff(a, b, np.mean, n_boot=n_boot, seed=0, alpha=alpha)
    _, _, hi_b = S.bootstrap_diff(a, b, np.mean, n_boot=n_boot, seed=0, alpha=alpha / max(1, k))
    beats = est < 0 and hi < 0
    verdict = "beats" if beats else "does not beat"
    if beats and not hi_b < 0:
        verdict = "beats (not significant after Bonferroni)"
    return {**out, "diff": est, "lo": lo, "hi": hi, "verdict": verdict, "label": "ok",
            "bonferroni_alpha": alpha / max(1, k)}


def _reports_by_run(run_ids: list[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    if not run_ids:
        return out
    with connect() as conn:
        q = f"SELECT run_id, agent, score, confidence, error FROM agent_reports WHERE run_id IN ({','.join('?' * len(run_ids))})"
        for r in conn.execute(q, run_ids):
            out[r["run_id"]].append({"agent": r["agent"], "score": r["score"], "confidence": r["confidence"],
                                     "error": r["error"]})
    return out


def _ablation(primary: list[dict], n_boot: int, min_n: int, lam: float) -> dict:
    run_ids = [r["run_id"] for r in primary]
    reps = _reports_by_run(run_ids)
    with connect() as conn:
        agg = {r["run_id"]: dict(r) for r in conn.execute(
            f"SELECT run_id, s_raw, s_final, adjustment FROM aggregates WHERE stage = 'judge' AND run_id IN "
            f"({','.join('?' * len(run_ids))})", run_ids)} if run_ids else {}
        weights = {r["run_id"]: json.loads(r["run_json"] or "{}").get("weights", {}) for r in conn.execute(
            f"SELECT run_id, run_json FROM runs WHERE run_id IN ({','.join('?' * len(run_ids))})", run_ids)} \
            if run_ids else {}
    runs = []
    for r in primary:
        a = agg.get(r["run_id"])
        if not a:
            continue
        runs.append({**r, **a, "weights": weights.get(r["run_id"], {}), "reports": reps.get(r["run_id"], [])})
    out = {}
    full_brier = None
    for name in ablation.variant_names(runs):
        rows = []
        for run in runs:
            p = ablation.variant_prob_up(run, name, lam)
            if p is not None:
                rows.append({**run, "prob_up": p})
        b = _metric("brier", rows, n_boot, min_n) if rows else {"value": None, "n": 0, "label": "insufficient data"}
        out[name] = {"n": b.get("n", 0), "brier": b.get("value"), "label": b.get("label")}
        if name == "full":
            full_brier = b.get("value")
    for d in out.values():
        d["delta_brier_vs_full"] = None if d["brier"] is None or full_brier is None else d["brier"] - full_brier
    return out


def _cell(rows: list[dict], n_boot: int, min_n: int, lam: float, k: int) -> dict:
    by_fc: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_fc[r["forecaster"]].append(r)
    primary_id = next((r["forecaster"] for r in rows if r["is_primary"]), None)
    primary = by_fc.get(primary_id, [])
    reps = _reports_by_run([r["run_id"] for r in primary])
    cell = {
        "primary": primary_id, "n_runs": len(primary),
        "label": "exploratory — no verdict",
        "forecasters": {fid: {m: _metric(m, fr, n_boot, min_n) for m in METRICS} for fid, fr in sorted(by_fc.items())},
        "vs": {fid: compare(primary, fr, n_boot, min_n, role="exploratory") for fid, fr in sorted(by_fc.items())
               if fid != primary_id},
        "degraded_runs": sum(1 for r in primary if json.loads(r.get("degraded_json") or "[]")),
    }
    cell["vs"]["coin_flip"] = compare(primary, None, n_boot, min_n, role="exploratory")
    agents = _metric("per_agent_accuracy", [{**r, "reports": reps.get(r["run_id"], [])} for r in primary], n_boot, min_n)
    cell["per_agent"] = agents.get("detail", {}).get("agents", {})
    by_model: dict[str, list[dict]] = defaultdict(list)
    for r in primary:
        by_model[json.loads(r["models_json"] or "{}").get("analyst", "?")].append(r)
    cell["per_model"] = {m: {"brier": _metric("brier", fr, n_boot, min_n), "hit_rate": _metric("hit_rate", fr, n_boot, min_n)}
                         for m, fr in sorted(by_model.items())}
    cell["ablation"] = _ablation(primary, n_boot, min_n, lam)
    return cell


def _tags(r: dict) -> list[str]:
    return json.loads(r.get("tags_json") or "[]")


def confirmatory_cells(rows: list[dict]) -> dict[str, list[dict]]:
    """Plan v2 §2: scheduled runs only; pooled across assets per horizon, plus scalp per asset type."""
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if "scheduled" not in _tags(r):
            continue
        cells[f"exp{r['experiment_id']}|{r['mode']}|{r['horizon']}|pooled"].append(r)
        if r["mode"] == "scalp" and r["horizon"] in SCALP_HORIZONS:
            cells[f"exp{r['experiment_id']}|scalp|{r['horizon']}|{r['asset_type']}"].append(r)
    return cells


SMOKE_SQL = ("SELECT r.run_id, r.created_at, r.ticker, r.mode, r.horizon, r.target_time, r.cost_usd, r.models_json,"
             " f.forecaster, f.is_primary, f.prob_up, f.p10, f.p50, f.p90, f.price_now, e.actual_price, e.hit,"
             " e.in_band, e.brier FROM runs r JOIN forecasts f ON f.run_id = r.run_id"
             " LEFT JOIN evaluations e ON e.forecast_id = f.id WHERE COALESCE(r.tags_json, '[]') LIKE ?")


def smoke_tests(experiment_id: int | None = None) -> list[dict]:
    """Plan v2 §5: runs tagged smoke with their own outcomes (pending until due), no verdict."""
    q, a = SMOKE_SQL, ['%"smoke"%']
    if experiment_id is not None:
        q += " AND r.experiment_id = ?"
        a.append(experiment_id)
    out: dict[str, dict] = {}
    try:
        with connect() as conn:
            for r in conn.execute(q + " ORDER BY r.created_at, f.is_primary DESC, f.forecaster", a):
                run = out.setdefault(r["run_id"], {
                    "run_id": r["run_id"], "created_at": r["created_at"], "ticker": r["ticker"], "mode": r["mode"],
                    "horizon": r["horizon"], "target_time": r["target_time"], "cost_usd": r["cost_usd"],
                    "models": json.loads(r["models_json"] or "{}"), "verdict": None, "forecasts": {}})
                run["forecasts"][r["forecaster"]] = {k: r[k] for k in ("is_primary", "prob_up", "p10", "p50", "p90",
                                                                         "price_now", "actual_price", "hit", "in_band",
                                                                         "brier")}
    except MissingDatabase:
        return []
    for run in out.values():
        run["status"] = "evaluated" if any(f["actual_price"] is not None for f in run["forecasts"].values()) else "pending"
    return list(out.values())


def build_report(experiment_id: int | None = None) -> dict:
    s = _settings()
    n_boot, min_n, lam = s.evaluation.bootstrap_samples, s.evaluation.min_n, s.forecast.lambda_
    rows = evaluated_forecasts(experiment_id)          # headline runs: no mock, legacy or smoke
    alpha_k = 0.05 / CONFIRMATORY_K
    confirmatory = {}
    for c, rs in sorted(confirmatory_cells(rows).items()):
        prim = [r for r in rs if r["is_primary"]]
        base = [r for r in rs if r["forecaster"] == "random_walk"]
        confirmatory[c] = {**compare(prim, base, n_boot, FIRST_N, alpha=alpha_k, k=1, role="confirmatory",
                                     first_n=FIRST_N), "alpha": alpha_k}
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        cells[f"exp{r['experiment_id']}|{r['mode']}|{r['horizon']}|{r['asset_type']}"].append(r)
    excluded = evaluated_forecasts(experiment_id, include_excluded=True)
    n_excl = len({r["run_id"] for r in excluded}) - len({r["run_id"] for r in rows})
    return {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "plan": PLAN_VERSION,
        "experiment_id": experiment_id, "n_boot": n_boot, "min_n": min_n,
        "n_evaluated_runs": len({r["run_id"] for r in rows}),
        "n_scheduled_runs": len({r["run_id"] for r in rows if "scheduled" in _tags(r)}),
        "n_excluded_runs": n_excl,
        "multiple_comparisons": (f"{CONFIRMATORY_K} confirmatory comparisons (primary vs random_walk); "
                                 f"alpha/k = {alpha_k:.4f}. Everything else is exploratory or secondary (no verdict)."),
        "confirmatory": confirmatory,
        "cells": {c: _cell(rs, n_boot, min_n, lam, 1) for c, rs in sorted(cells.items())},
        "smoke_tests": smoke_tests(experiment_id),
    }


def _f(v, nd=3):
    return "—" if v is None else f"{v:.{nd}f}"


def to_markdown(rep: dict) -> str:
    lines = [f"# Sextant evaluation report ({rep['created_at']})", "",
             f"Plan: {rep['plan']} · bootstrap {rep['n_boot']} · evaluated runs {rep['n_evaluated_runs']} "
             f"(scheduled {rep['n_scheduled_runs']}) · excluded (mock / legacy / smoke) {rep['n_excluded_runs']}",
             "", rep["multiple_comparisons"], "",
             "Plan v2.1: no scheduler is built, so no confirmatory cell can reach a verdict; all results are exploratory.",
             "", "Research and education only. Not financial advice.", "",
             "## Confirmatory (primary vs random_walk)", ""]
    if rep["confirmatory"]:
        lines += ["| cell | n | Brier diff | CI (1 - alpha/k) | verdict |", "|---|---|---|---|---|"]
        for c, v in rep["confirmatory"].items():
            ci = f"[{_f(v.get('lo'))}, {_f(v.get('hi'))}]" if "lo" in v else "—"
            lines.append(f"| {c} | {v['n']} | {_f(v.get('diff'))} | {ci} | {v['verdict']} |")
    else:
        lines.append("No scheduled run has been evaluated: no confirmatory cell has data.")
    lines += ["", "## Exploratory (no verdict)", ""]
    if not rep["cells"]:
        lines.append("None.")
    for cell, c in rep["cells"].items():
        lines += [f"### {cell} — primary `{c['primary']}`, n = {c['n_runs']}", "",
                  "| forecaster | Brier | hit rate (Wilson) | coverage | MAPE |", "|---|---|---|---|---|"]
        for fid, m in c["forecasters"].items():
            h = m["hit_rate"]
            lines.append(f"| {fid} | {_f(m['brier'].get('value'))} | {_f(h.get('value'))} [{_f(h.get('lo'))}, "
                         f"{_f(h.get('hi'))}] n={h.get('n')} | {_f(m['band_coverage'].get('value'))} | "
                         f"{_f(m['mape'].get('value'))} |")
        lines.append("")
    lines += ["", "## Smoke tests (no verdict)", ""]
    if rep["smoke_tests"]:
        lines += ["| run | ticker | mode / horizon | created (UTC) | target (UTC) | cost | primary P(up) | P10 / P50 / P90 |"
                  " status | actual | baselines P(up) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for s in rep["smoke_tests"]:
            p = next((f for f in s["forecasts"].values() if f["is_primary"]), {})
            bl = ", ".join(f"{k} {v['prob_up']:.2f}" for k, v in s["forecasts"].items() if not v["is_primary"])
            lines.append(f"| {s['run_id'][:8]} | {s['ticker']} | {s['mode']} {s['horizon']} | {s['created_at'][:16]} | "
                         f"{(s['target_time'] or '')[:16]} | ${(s['cost_usd'] or 0):.4f} | {_f(p.get('prob_up'), 2)} | "
                         f"{_f(p.get('p10'), 2)} / {_f(p.get('p50'), 2)} / {_f(p.get('p90'), 2)} | {s['status']} | "
                         f"{_f(p.get('actual_price'), 2)} | {bl} |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def save_report(rep: dict) -> int:
    with connect() as conn:
        cur = conn.execute("INSERT INTO reports (created_at, experiment_id, period, result_json, markdown) VALUES (?,?,?,?,?)",
                           (rep["created_at"], rep["experiment_id"], None, json.dumps(rep, default=str), to_markdown(rep)))
        return int(cur.lastrowid)
