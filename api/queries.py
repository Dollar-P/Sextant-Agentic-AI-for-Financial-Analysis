"""Read-only queries behind the API's GET routes (core.store.connect(readonly=True)).

Every number the UI shows comes with its provenance:
- tool data → snapshot id (source, URL, fetched_at, as_of, params, point-in-time);
- price_now and sigma → the price_and_sigma stage snapshot (run_json.stage_snapshots);
- features → plugin id@version, description, unit and the snapshots they were computed from;
- forecasts → forecaster id@version with the resolved params from the experiment config, and their inputs;
- evaluations → evaluation/evaluator.py (actual price from bars at the target time) and evaluated_at.
Runs tagged mock / legacy / smoke carry `excluded_from_headline` with the reason.
"""
from __future__ import annotations

import json
import zlib
from datetime import datetime, timezone
from typing import Any

from core.asset import normalize
from core.store import EXCLUDED_TAGS, MissingDatabase, connect, headline_filter, usage_has_telemetry

def rows(sql: str, args: tuple | list = ()) -> list[dict]:
    try:
        with connect(readonly=True) as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]
    except MissingDatabase:
        return []


def one(sql: str, args: tuple | list = ()) -> dict | None:
    r = rows(sql, args)
    return r[0] if r else None


def _j(v: str | None, default: Any) -> Any:
    try:
        return json.loads(v) if v else default
    except (TypeError, ValueError):
        return default


def exclusion(tags: list[str]) -> list[str]:
    """Tags that keep a run out of headline statistics (core.store.EXCLUDED_TAGS)."""
    return [t for t in tags if t in EXCLUDED_TAGS]


# --- runs -----------------------------------------------------------------------------------------------------

RUN_LIST = ("SELECT r.id, r.run_id, r.experiment_id, r.created_at, r.ticker, r.asset_type, r.mode, r.horizon, r.target_time,"
            " r.pipeline_id, r.status, r.tags_json, r.cost_usd, r.source, r.models_json, r.elapsed_s,"
            " f.forecaster, f.price_now, f.p10, f.p50, f.p90, f.prob_up, e.actual_price, e.evaluated_at"
            " FROM runs r LEFT JOIN forecasts f ON f.run_id = r.run_id AND f.is_primary = 1"
            " LEFT JOIN evaluations e ON e.forecast_id = f.id"
            " LEFT JOIN experiments x ON x.id=r.experiment_id WHERE 1=1")

_KNOWN_PROVIDER = """COALESCE(NULLIF(json_extract(x.config_json, '$.provider'), ''),
 (SELECT CASE WHEN COUNT(DISTINCT provider)=1 THEN MIN(provider) END FROM llm_usage WHERE run_id=r.run_id),
 CASE WHEN COALESCE(r.tags_json,'[]') LIKE '%"mock"%' THEN 'mock' END)"""
PROVIDER = f"""CASE ({_KNOWN_PROVIDER}) WHEN 'local' THEN 'openai_compat' WHEN 'openai-compat' THEN 'openai_compat'
 WHEN 'openai_compat' THEN 'openai_compat' WHEN 'gemini' THEN 'gemini' WHEN 'claude' THEN 'claude'
 WHEN 'mock' THEN 'mock' ELSE 'unknown' END"""
OUTCOME_AVAILABLE = """r.status='done' AND f.id IS NOT NULL AND r.target_time IS NOT NULL
 AND COALESCE(r.tags_json, '[]') NOT LIKE '%"mock"%'"""


def list_runs(limit: int = 100, ticker: str | None = None, mode: str | None = None, experiment: int | None = None,
              tag: str | None = None, headline_only: bool = False, *, horizon=None, provider=None,
              date_from=None, date_to=None, outcome=None, cursor=None) -> list[dict]:
    q, a = RUN_LIST.replace("SELECT r.id", f"SELECT {PROVIDER} AS provider, r.id", 1), []
    if ticker and ticker.strip():
        q += " AND r.ticker IN (?, ?)"
        a.extend((normalize(ticker), ticker.strip().upper()))
    if mode:
        q += " AND r.mode = ?"
        a.append(mode)
    if experiment is not None:
        q += " AND r.experiment_id = ?"
        a.append(experiment)
    if tag:
        q += " AND EXISTS (SELECT 1 FROM json_each(COALESCE(r.tags_json, '[]')) WHERE value=?)"
        a.append(tag)
    if headline_only:
        q += f" AND {headline_filter('r')}"
    for value, predicate in ((horizon, "r.horizon=?"), (provider, f"({PROVIDER})=?"),
                             (date_from, "julianday(r.created_at)>=julianday(?)"),
                             (date_to, "julianday(r.created_at)<julianday(?, '+1 day')")):
        if value is not None:
            q += f" AND {predicate}"
            a.append(value)
    if outcome:
        outcome_filter = {"evaluated": "e.actual_price IS NOT NULL",
                          "pending": f"e.actual_price IS NULL AND ({OUTCOME_AVAILABLE})",
                          "unavailable": f"e.actual_price IS NULL AND NOT ({OUTCOME_AVAILABLE})"}
        q += f" AND ({outcome_filter[outcome]})"
    if cursor:
        q += " AND (r.created_at, r.id) < (?,?)"
        a.extend(cursor)
    q += " ORDER BY r.created_at DESC, r.id DESC LIMIT ?"
    a.append(limit)
    out = []
    from core.config import load_settings
    from evaluation.evaluator import outcome_state

    settings, now = load_settings(), datetime.now(timezone.utc)
    for r in rows(q, a):
        tags = _j(r.pop("tags_json"), [])
        excl = exclusion(tags)
        out.append({**r, "models": _j(r.pop("models_json"), {}), "tags": tags, "excluded_from_headline": excl,
                    "elapsed_s": r["elapsed_s"] if (r["elapsed_s"] or 0) > 0 else None,
                    "outcome_state": outcome_state(r, tags, settings, now),
                    "outcome": "evaluated" if r["actual_price"] is not None else "pending"})
    return out


def usage_rows(run_id: str) -> list[dict]:
    try:
        with connect(readonly=True) as conn:
            extra = ", telemetry_json" if usage_has_telemetry(conn) else ""
            result = [dict(r) for r in conn.execute(
                "SELECT agent, provider, model, input_tokens, output_tokens, thinking_tokens, search_calls, cost_usd,"
                f" latency_ms{extra} FROM llm_usage WHERE run_id=? ORDER BY id", (run_id,))]
    except MissingDatabase:
        return []
    for r in result:
        if telemetry := _j(r.pop("telemetry_json", None), None):
            r.update(telemetry)
    return result


def telemetry_summary(usage: list[dict]) -> dict | None:
    measured = [r for r in usage if "operation" in r]
    if not measured:
        return None
    return {"measured_requests": len(measured),
            "repairs": sum(r["operation"] == "repair" for r in measured),
            "probes": sum(r["operation"] == "probe" for r in measured),
            "input_tokens": sum(r["input_tokens"] for r in measured),
            "output_tokens": sum(r["output_tokens"] for r in measured),
            "thinking_tokens": sum(r["thinking_tokens"] for r in measured),
            "request_ms": sum(r["latency_ms"] for r in measured),
            "cached_input_tokens": sum(r["cached_input_tokens"] or 0 for r in measured)
                if any(r["cached_input_tokens"] is not None for r in measured) else None,
            "cache_reports": sum(r["cached_input_tokens"] is not None for r in measured),
            "search_enabled_requests": sum(r.get("search_enabled", False) for r in measured),
            "reported_search_queries": sum(r.get("reported_search_queries", 0) for r in measured),
            "returned_sources": sum(r.get("returned_sources", 0) for r in measured)}


def _plugin_index(config: dict) -> dict[tuple[str, str], dict]:
    return {(p["kind"], p["id"]): p for p in config.get("plugins", [])}


def _feature_meta(plugin: str, name: str, version: str) -> dict:
    from core.registry import default_registry

    p = default_registry().get("feature", plugin)
    o = p.manifest.outputs.get(name) if p is not None and p.manifest.version == version else None
    return {"description": o.description if o else None, "unit_declared": o.unit if o else None}


def run_detail(run_id: str) -> dict | None:
    r = one("SELECT * FROM runs WHERE run_id = ?", (run_id,))
    if r is None:
        return None
    tags = _j(r.pop("tags_json"), [])
    run_json = _j(r.pop("run_json"), {})
    exp = one("SELECT id, config_hash, note, config_json FROM experiments WHERE id = ?", (r["experiment_id"],)) or {}
    config = _j(exp.pop("config_json", None), {})
    plugins = _plugin_index(config)
    legacy = "legacy" in tags
    stage_snaps = run_json.get("stage_snapshots") or {}
    price_snap = stage_snaps.get("price_and_sigma")

    snaps = rows("SELECT id, tool, args_hash, source_id, url, fetched_at, as_of, point_in_time FROM snapshots"
                 " WHERE run_id = ? ORDER BY id", (run_id,))
    judge = one("SELECT * FROM aggregates WHERE run_id = ? AND stage = 'judge'", (run_id,)) or {}
    agg = one("SELECT * FROM aggregates WHERE run_id = ? AND stage = 'aggregate'", (run_id,)) or {}

    forecasts = []
    for f in rows("SELECT f.*, e.evaluated_at, e.actual_price, e.hit, e.in_band, e.abs_pct_error, e.brier, e.log_loss"
                  " FROM forecasts f LEFT JOIN evaluations e ON e.forecast_id = f.id WHERE f.run_id = ?"
                  " ORDER BY f.is_primary DESC, f.forecaster", (run_id,)):
        fan = _j(f.pop("fan_json"), {})
        p = plugins.get(("forecaster", f["forecaster"]))
        if legacy:
            prov = {"kind": "legacy", "text": "imported legacy forecast (read-only); no snapshot recorded",
                    "legacy_prediction_id": run_json.get("legacy_prediction_id")}
        else:
            prov = {"kind": "forecaster", "plugin": f["forecaster"], "version": f["version"],
                    "params": (p or {}).get("params"), "seed": r["seed"] if f["forecaster"] == "monte_carlo_gbm" else None,
                    "inputs": {"price_now": {"snapshot_id": price_snap}, "sigma_per_step": {"snapshot_id": price_snap},
                               **({"s_final": {"stage": "judge", "value": judge.get("s_final")}} if f["is_primary"] else {})}}
        ev = None
        if f["evaluated_at"]:
            ev = {k: f[k] for k in ("evaluated_at", "actual_price", "hit", "in_band", "abs_pct_error", "brier", "log_loss")}
            ev["provenance"] = {"kind": "evaluator", "evaluated_at": f["evaluated_at"],
                                "text": "Outcome on an imported run. The source bar is unavailable." if legacy else
                                "evaluation/evaluator.py: actual price from bars at the target time (yfinance)"}
        for k in ("evaluated_at", "actual_price", "hit", "in_band", "abs_pct_error", "brier", "log_loss"):
            f.pop(k, None)
        forecasts.append({**f, "is_primary": bool(f["is_primary"]), "fan": fan, "evaluation": ev, "provenance": prov})

    reports = []
    for a in rows("SELECT * FROM agent_reports WHERE run_id = ? ORDER BY rowid", (run_id,)):
        rep = _j(a.pop("report_json"), {})
        reports.append({**rep, "agent": a["agent"], "agent_version": a["agent_version"], "prompt_id": a["prompt_id"],
                        "model": a["model"], "score": a["score"], "confidence": a["confidence"],
                        "flags": _j(a["flags_json"], []), "error": a["error"],
                        "weight": (run_json.get("weights") or {}).get(a["agent"])})

    features = []
    for ft in rows("SELECT * FROM features WHERE run_id = ? ORDER BY plugin, name", (run_id,)):
        features.append({"plugin": ft["plugin"], "version": ft["version"], "name": ft["name"],
                         "value": ft["value_num"] if ft["value_num"] is not None else _j(ft["value_text"], ft["value_text"]),
                         "unit": ft["unit"], "snapshot_ids": _j(ft["snapshot_ids_json"], []),
                         **_feature_meta(ft["plugin"], ft["name"], ft["version"])})

    models, degraded = _j(r.pop("models_json"), {}), _j(r.pop("degraded_json"), [])
    run = {**r, "tags": tags, "models": models, "degraded": degraded}
    usage = usage_rows(run_id)
    telemetry = telemetry_summary(usage)
    return {
        "run": run,
        "excluded_from_headline": exclusion(tags),
        "experiment": {**exp, "config": config} if exp else None,
        "price": {"price_now": forecasts[0]["price_now"] if forecasts else None,
                  "sigma_per_step": forecasts[0]["sigma_per_step"] if forecasts else None,
                  "sigma_source": run_json.get("sigma_source"), "snapshot_id": price_snap},
        "scores": {"s_raw": judge.get("s_raw", agg.get("s_raw")), "adjustment": judge.get("adjustment"),
                   "s_final": judge.get("s_final"), "confidence": judge.get("confidence"),
                   "aggregator": agg.get("plugin"), "weights": run_json.get("weights") or {}},
        "verdict": run_json.get("verdict"), "debate": run_json.get("debate") or [], "news": run_json.get("news"),
        "errors": run_json.get("errors") or [],
        "news_state": run_json.get("news_state"),
        "forecasts": forecasts, "reports": reports, "features": features, "snapshots": snaps, "usage": usage,
        **({"telemetry": telemetry} if telemetry else {}),
        **({"research_data": run_json["research_data"]} if "research_data" in run_json else {}),
    }


# --- snapshots ------------------------------------------------------------------------------------------------

def snapshot(sid: int) -> dict | None:
    s = one("SELECT * FROM snapshots WHERE id = ?", (sid,))
    if s is None:
        return None
    blob = s.pop("payload_zlib")
    s["payload"] = json.loads(zlib.decompress(blob)) if blob else None
    s["point_in_time"] = bool(s["point_in_time"])
    used_by = []
    for a in rows("SELECT agent, report_json FROM agent_reports WHERE run_id = ?", (s["run_id"],)):
        for tc in (_j(a["report_json"], {}).get("trace") or []):
            if tc.get("snapshot_id") == sid:
                used_by.append({"agent": a["agent"], "tool": tc.get("tool"), "args": tc.get("args")})
    feats = sorted({f["plugin"] for f in rows("SELECT plugin, snapshot_ids_json FROM features WHERE run_id = ?",
                                              (s["run_id"],)) if sid in _j(f["snapshot_ids_json"], [])})
    run = one("SELECT run_json FROM runs WHERE run_id = ?", (s["run_id"],))
    stages = [k for k, v in (_j(run["run_json"], {}).get("stage_snapshots") or {}).items() if v == sid] if run else []
    s["used_by"] = {"agents": used_by, "features": feats, "stages": stages}
    s["verified"] = s["source_id"] is not None and ":" not in (s["source_id"] or "")   # external MCP → unverified
    return s


# --- experiments ----------------------------------------------------------------------------------------------

def list_experiments() -> list[dict]:
    exps = rows("SELECT id, created_at, config_hash, note, config_json FROM experiments ORDER BY id")
    counts: dict[int, dict] = {}
    for r in rows("SELECT experiment_id, tags_json FROM runs"):
        c = counts.setdefault(r["experiment_id"], {"runs": 0, "excluded": 0})
        c["runs"] += 1
        c["excluded"] += bool(exclusion(_j(r["tags_json"], [])))
    for e in exps:
        config = _j(e.pop("config_json"), {})
        e.update(provider=config.get("provider"), models=config.get("models") or {},
                 pipeline=(config.get("pipeline") or {}).get("id") if isinstance(config.get("pipeline"), dict) else None,
                 **counts.get(e["id"], {"runs": 0, "excluded": 0}))
    return exps


def experiment(eid: int) -> dict | None:
    e = one("SELECT * FROM experiments WHERE id = ?", (eid,))
    if e is None:
        return None
    e["config"] = _j(e.pop("config_json"), {})
    return e


def flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    """{"a": {"b": 1}, "plugins": [{"kind": "x", "id": "y", ...}]} → {"a.b": 1, "plugins.x:y.version": ...}."""
    out: dict[str, Any] = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flatten(v, f"{prefix}{k}."))
    elif isinstance(d, list) and d and all(isinstance(x, dict) and "id" in x for x in d):
        for x in d:
            key = f"{x.get('kind', '')}:{x['id']}" if "kind" in x else str(x["id"])
            out.update(flatten({k: v for k, v in x.items() if k not in ("kind", "id")}, f"{prefix}{key}."))
    else:
        out[prefix.rstrip(".")] = d
    return out


def diff_experiments(a: int, b: int) -> dict | None:
    ea, eb = experiment(a), experiment(b)
    if ea is None or eb is None:
        return None
    fa, fb = flatten(ea["config"]), flatten(eb["config"])
    changes = [{"key": k, "a": fa.get(k), "b": fb.get(k)} for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k)]
    return {"a": {k: ea[k] for k in ("id", "config_hash", "note")}, "b": {k: eb[k] for k in ("id", "config_hash", "note")},
            "changes": changes}


# --- evaluation -----------------------------------------------------------------------------------------------

def pending_forecasts(limit: int = 200, experiment: int | None = None) -> list[dict]:
    """Primary forecasts with no evaluation yet (headline and excluded, each tagged)."""
    from core.config import load_settings
    from evaluation.evaluator import outcome_state

    out, settings, now = [], load_settings(), datetime.now(timezone.utc)
    scope = " AND r.experiment_id=?" if experiment is not None else ""
    args = (experiment, limit) if experiment is not None else (limit,)
    for r in rows("SELECT r.run_id, r.experiment_id, r.ticker, r.mode, r.horizon, r.created_at, r.target_time,"
                  " r.status, r.tags_json, f.prob_up, f.forecaster"
                  " FROM runs r JOIN forecasts f ON f.run_id = r.run_id AND f.is_primary = 1"
                  " LEFT JOIN evaluations e ON e.forecast_id = f.id WHERE e.forecast_id IS NULL" + scope +
                  " ORDER BY r.target_time, r.id LIMIT ?", args):
        tags = _j(r.pop("tags_json"), [])
        out.append({**r, "tags": tags, "excluded_from_headline": exclusion(tags),
                    "outcome_state": outcome_state(r, tags, settings, now)})
    return out


def excluded_counts(experiment: int | None = None) -> dict[str, int]:
    c = {t: 0 for t in EXCLUDED_TAGS}
    q = "SELECT tags_json FROM runs"
    for r in rows(q if experiment is None else q + " WHERE experiment_id=?", () if experiment is None else (experiment,)):
        for t in exclusion(_j(r["tags_json"], [])):
            c[t] += 1
    return c


def saved_reports(experiment: int | None = None) -> list[dict]:
    q = "SELECT id, created_at, experiment_id, period FROM reports"
    return rows(q + (" WHERE experiment_id=?" if experiment is not None else "") + " ORDER BY id DESC",
                () if experiment is None else (experiment,))


def saved_report(rid: int) -> dict | None:
    r = one("SELECT * FROM reports WHERE id = ?", (rid,))
    if r:
        r["result"] = _j(r.pop("result_json"), {})
    return r
