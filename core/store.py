"""SQLite store (ARCHITECTURE §7): one file, `data/sextant.db` or `$SEXTANT_DB`.

Replaces Funny Oracle `core/db.py` + `core/cache.py`. New schema; no Arena/Pro "worlds". The TTL cache API
(`cache_get`, `cache_set`, `cached`) is ported unchanged: errors are not cached.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Callable, Iterator

from core import ROOT

_lock = threading.RLock()
_initialized: set[str] = set()
_READONLY: ContextVar[bool] = ContextVar("sextant_store_readonly", default=False)

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, config_hash TEXT NOT NULL,
    config_json TEXT NOT NULL, note TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_exp_hash ON experiments(config_hash);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT UNIQUE NOT NULL,
    experiment_id INTEGER REFERENCES experiments(id), created_at TEXT NOT NULL,
    ticker TEXT NOT NULL, asset_type TEXT NOT NULL, mode TEXT NOT NULL, horizon TEXT NOT NULL,
    target_time TEXT NOT NULL, pipeline_id TEXT, status TEXT NOT NULL, error TEXT, as_of TEXT,
    degraded_json TEXT, search_mode TEXT, models_json TEXT, think_preset TEXT, seed INTEGER,
    tags_json TEXT DEFAULT '[]',            -- e.g. ["legacy"] (MIGRATION D10)
    elapsed_s REAL, cost_usd REAL, cost_actual_usd REAL, source TEXT, run_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_exp ON runs(experiment_id);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, tool TEXT NOT NULL, args_hash TEXT NOT NULL,
    source_id TEXT, url TEXT, fetched_at TEXT, as_of TEXT, point_in_time INTEGER NOT NULL DEFAULT 0,
    payload_zlib BLOB
);
CREATE INDEX IF NOT EXISTS ix_snap_run ON snapshots(run_id);
CREATE TABLE IF NOT EXISTS features (
    run_id TEXT NOT NULL, plugin TEXT NOT NULL, version TEXT NOT NULL, name TEXT NOT NULL,
    value_num REAL, value_text TEXT, unit TEXT, snapshot_ids_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_feat_run ON features(run_id);
CREATE TABLE IF NOT EXISTS agent_reports (
    run_id TEXT NOT NULL, agent TEXT NOT NULL, agent_version TEXT, prompt_id TEXT, model TEXT,
    score REAL, confidence REAL, report_json TEXT, flags_json TEXT, error TEXT
);
CREATE INDEX IF NOT EXISTS ix_rep_run ON agent_reports(run_id);
CREATE TABLE IF NOT EXISTS aggregates (
    run_id TEXT NOT NULL, stage TEXT NOT NULL, plugin TEXT, s_raw REAL, s_final REAL, adjustment REAL,
    confidence REAL, detail_json TEXT
);
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, forecaster TEXT NOT NULL, version TEXT,
    is_primary INTEGER NOT NULL DEFAULT 0, price_now REAL, p10 REAL, p50 REAL, p90 REAL, prob_up REAL,
    sigma_per_step REAL, steps INTEGER, step_label TEXT, fan_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_fc_run ON forecasts(run_id);
CREATE TABLE IF NOT EXISTS evaluations (
    forecast_id INTEGER PRIMARY KEY REFERENCES forecasts(id), evaluated_at TEXT NOT NULL, actual_price REAL,
    hit INTEGER, in_band INTEGER, abs_pct_error REAL, brier REAL, log_loss REAL, pinball_json TEXT
);
CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, created_at TEXT NOT NULL, agent TEXT, provider TEXT,
    model TEXT, input_tokens INTEGER, output_tokens INTEGER, thinking_tokens INTEGER, search_calls INTEGER,
    cost_usd REAL, latency_ms REAL, telemetry_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_usage_run ON llm_usage(run_id);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, experiment_id INTEGER, period TEXT,
    result_json TEXT, markdown TEXT
);
CREATE TABLE IF NOT EXISTS backtests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, kind TEXT, config_json TEXT, period TEXT,
    status TEXT, progress REAL DEFAULT 0, result_json TEXT, error TEXT
);
"""

TABLES = ("experiments", "runs", "snapshots", "features", "agent_reports", "aggregates", "forecasts",
          "evaluations", "llm_usage", "cache", "reports", "backtests")


# Runs with these tags never count: evaluation, metrics, reports, calibration and cost estimates all filter with
# headline_filter(). "mock" = no real model (--mock); "legacy" = imported Funny Oracle predictions (MIGRATION D10);
# "smoke" = real-model check runs, no verdict (docs/evaluation_plan_v2.md §5).
EXCLUDED_TAGS = ("mock", "legacy", "smoke")
RUN_TAGS = ("smoke", "scheduled")          # tags a caller may set on a run


def headline_filter(alias: str = "") -> str:
    """SQL condition on `runs` (optionally aliased) that keeps only runs allowed in headline statistics."""
    col = f"{alias}.tags_json" if alias else "tags_json"
    return " AND ".join(f"COALESCE({col}, '[]') NOT LIKE '%\"{t}\"%'" for t in EXCLUDED_TAGS)


def run_tags(provider: str, extra: list[str] | None = None) -> list[str]:
    bad = set(extra or []) - set(RUN_TAGS)
    if bad:
        raise ValueError(f"unknown run tag(s) {sorted(bad)}; allowed: {list(RUN_TAGS)}")
    tags = list(dict.fromkeys(extra or []))
    if provider == "mock" and "mock" not in tags:
        tags.append("mock")
    return tags


def db_path() -> Path:
    p = Path(os.environ.get("SEXTANT_DB") or "data/sextant.db")
    return p if p.is_absolute() else ROOT / p


def usage_has_telemetry(conn: sqlite3.Connection) -> bool:
    return any(r[1] == "telemetry_json" for r in conn.execute("PRAGMA table_info(llm_usage)"))


class MissingDatabase(sqlite3.OperationalError):
    """The configured database file is absent during a read-only open."""


@contextmanager
def connect(path: Path | str | None = None, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    """Connection with the schema applied (once per path per process); commits on success.

    readonly=True (generic extension point; the API's read routes use it): SQLite `mode=ro`, no schema, no
    commit, nothing created. Any write raises sqlite3.OperationalError; a missing file raises too."""
    p = Path(path) if path else db_path()
    if readonly or _READONLY.get():
        try:
            conn = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=15)
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_CANTOPEN:
                try:
                    p.stat()
                except FileNotFoundError:
                    raise MissingDatabase(f"Database does not exist: {p}") from exc
            raise
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        conn = sqlite3.connect(p, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            if str(p) not in _initialized:
                conn.executescript(SCHEMA)
                # First writable open upgrades the nullable usage field. A read-only open never upgrades.
                conn.execute("BEGIN IMMEDIATE")
                if not usage_has_telemetry(conn):
                    conn.execute("ALTER TABLE llm_usage ADD COLUMN telemetry_json TEXT")
                conn.commit()
                _initialized.add(str(p))
            yield conn
            conn.commit()
        finally:
            conn.close()


@contextmanager
def readonly_scope() -> Iterator[None]:
    """Every connect() inside this block (this task / thread context, incl. asyncio.to_thread) is read-only, so
    readers that call connect() without arguments (reports, cost, experiments) cannot write. The TTL cache is
    read if present and never written (a miss simply recomputes)."""
    token = _READONLY.set(True)
    try:
        yield
    finally:
        _READONLY.reset(token)


# --- TTL cache (Funny Oracle core/cache.py) ---------------------------------------------------------------------

def cache_get(key: str, path: Path | str | None = None) -> Any | None:
    try:
        with connect(path) as conn:
            row = conn.execute("SELECT value_json, expires_at FROM cache WHERE key = ?", (key,)).fetchone()
    except MissingDatabase:
        return None
    if row is None or row[1] < time.time():
        return None
    return json.loads(row[0])


def cache_set(key: str, value: Any, ttl: float, path: Path | str | None = None) -> None:
    if _READONLY.get():
        return                                          # read-only scope: never write the cache
    with connect(path) as conn:
        conn.execute("INSERT OR REPLACE INTO cache (key, value_json, expires_at) VALUES (?, ?, ?)",
                     (key, json.dumps(value, default=str), time.time() + ttl))


def cached(key: str, ttl: float, fn: Callable[[], Any], path: Path | str | None = None) -> Any:
    """Return cached value or compute, store, and return it. Errors are not cached."""
    hit = cache_get(key, path)
    if hit is not None:
        return hit
    value = fn()
    if not (isinstance(value, dict) and value.get("error")):
        cache_set(key, value, ttl, path)
    return value
