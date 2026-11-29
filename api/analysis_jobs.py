"""Additive durable job storage. The saved research transaction is authoritative."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from api.analysis_profiles import AnalysisError, Launch
from core import store

ACTIVE = ("queued", "running")
VERSION = "analysis_v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_jobs (
    run_id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, preview_id TEXT UNIQUE NOT NULL,
    fingerprint TEXT NOT NULL, ticker TEXT NOT NULL, launch_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued','running','completed','partial','failed','cancelled','interrupted')),
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
    stage TEXT, cancel_requested_at TEXT, error_code TEXT, error_message TEXT,
    call_in_flight INTEGER NOT NULL DEFAULT 0, billing_uncertain INTEGER NOT NULL DEFAULT 0
)
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _table(conn, name) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def migrate() -> Path | None:
    """Caller holds execution ownership. Back up an existing DB before applying the migration."""
    path = store.db_path()
    backup = None
    if path.is_file():
        with store.connect(readonly=True) as source:
            if not _table(source, "sextant_migrations") or not source.execute(
                    "SELECT 1 FROM sextant_migrations WHERE name=?", (VERSION,)).fetchone():
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                backup = path.with_name(f"{path.name}.before-analysis-v1-{stamp}.bak")
                with sqlite3.connect(backup) as target:
                    source.backup(target)
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS sextant_migrations (name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
        conn.execute(SCHEMA)
        conn.execute("CREATE INDEX IF NOT EXISTS ix_analysis_ticker ON analysis_jobs(ticker, created_at DESC)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_analysis_active ON analysis_jobs((1)) "
                     "WHERE state IN ('queued','running')")
        conn.execute("INSERT OR IGNORE INTO sextant_migrations VALUES (?,?)", (VERSION, now()))
    return backup


def _saved_state(conn, run_id) -> str | None:
    row = conn.execute("SELECT error, run_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    missing = conn.execute("SELECT 1 FROM agent_reports WHERE run_id=? AND error IS NOT NULL LIMIT 1",
                           (run_id,)).fetchone()
    details = json.loads(row["run_json"] or "{}")
    return "partial" if row["error"] or missing or details.get("analysis_partial") else "completed"


def _terminal(conn, run_id, state, code=None, message=None):
    saved = _saved_state(conn, run_id)
    stamp = now()
    conn.execute("UPDATE analysis_jobs SET state=?, updated_at=?, finished_at=?, error_code=?, error_message=?, "
                 "billing_uncertain=billing_uncertain OR call_in_flight, call_in_flight=0 WHERE run_id=?",
                 (saved or state, stamp, stamp, None if saved else code, None if saved else message, run_id))


def recover():
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        pending = conn.execute("SELECT run_id FROM analysis_jobs WHERE state IN ('queued','running')").fetchall()
        for row in pending:
            _terminal(conn, row["run_id"], "interrupted", "interrupted",
                      "The server stopped before this analysis finished. Start a new preview to try again.")


def admission(launch: Launch, preview_id: str, request_id: str, run_id: str) -> tuple[str, bool]:
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = _request(conn, request_id, preview_id)
        if existing:
            return existing, False
        if conn.execute("SELECT 1 FROM analysis_jobs WHERE preview_id=?", (preview_id,)).fetchone():
            raise AnalysisError(409, "preview_used", "This preview has already been used. Check the asset’s analysis activity.")
        if conn.execute("SELECT 1 FROM analysis_jobs WHERE state IN ('queued','running')").fetchone():
            raise AnalysisError(409, "busy", "Another real analysis is active. Try again after it settles.")
        stamp = now()
        conn.execute("INSERT INTO analysis_jobs (run_id,request_id,preview_id,fingerprint,ticker,launch_json,state,"
                     "created_at,updated_at) VALUES (?,?,?,?,?,?,'queued',?,?)",
                     (run_id, request_id, preview_id, launch.fingerprint, launch.terms["ticker"],
                      json.dumps(launch.terms), stamp, stamp))
    return run_id, True


def _request(conn, request_id, preview_id):
    row = conn.execute("SELECT run_id, preview_id FROM analysis_jobs WHERE request_id=?", (request_id,)).fetchone()
    if row and row["preview_id"] != preview_id:
        raise AnalysisError(409, "idempotency_conflict", "This request ID belongs to a different preview.")
    return row["run_id"] if row else None


def existing_request(request_id, preview_id):
    try:
        with store.connect(readonly=True) as conn:
            return _request(conn, request_id, preview_id) if _table(conn, "analysis_jobs") else None
    except store.MissingDatabase:
        return None


def start(run_id) -> bool:
    with store.connect() as conn:
        stamp = now()
        return conn.execute("UPDATE analysis_jobs SET state='running', started_at=?, updated_at=? "
                            "WHERE run_id=? AND state='queued'", (stamp, stamp, run_id)).rowcount == 1


def finish(run_id, state, code=None, message=None):
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _terminal(conn, run_id, state, code, message)


def stage(run_id, name):
    with store.connect() as conn:
        conn.execute("UPDATE analysis_jobs SET stage=?, updated_at=? WHERE run_id=?", (name, now(), run_id))


def call_state(run_id, pending, accounted=True):
    with store.connect() as conn:
        conn.execute("UPDATE analysis_jobs SET call_in_flight=?, billing_uncertain=billing_uncertain OR ?, "
                     "updated_at=? WHERE run_id=?", (pending, not accounted, now(), run_id))


def begin_call(run_id, paid):
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return conn.execute(
            "UPDATE analysis_jobs SET call_in_flight=?, updated_at=? "
            "WHERE run_id=? AND state='running' AND cancel_requested_at IS NULL",
            (paid, now(), run_id),
        ).rowcount == 1


def cancel(run_id):
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT state FROM analysis_jobs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return
        if row["state"] in ACTIVE:
            conn.execute("UPDATE analysis_jobs SET cancel_requested_at=COALESCE(cancel_requested_at, ?), updated_at=? "
                         "WHERE run_id=?", (now(), now(), run_id))
            if row["state"] == "queued" or _saved_state(conn, run_id):
                _terminal(conn, run_id, "cancelled", "cancelled", "Analysis stopped before the next call.")


def cancellation_requested(run_id) -> bool:
    with store.connect(readonly=True) as conn:
        return conn.execute("SELECT cancel_requested_at FROM analysis_jobs WHERE run_id=?", (run_id,)).fetchone()[0] is not None


def summaries(*, run_id=None, ticker=None, state=None, limit=20) -> list[dict]:
    try:
        with store.connect(readonly=True) as conn:
            if not _table(conn, "analysis_jobs"):
                return []
            columns = {"j.run_id": run_id, "j.ticker": ticker, "j.state": state}
            filters = [(column, value) for column, value in columns.items() if value is not None]
            where = "WHERE " + " AND ".join(f"{column}=?" for column, _ in filters) if filters else ""
            args = [value for _, value in filters]
            rows = conn.execute(f"""
                SELECT j.*, r.run_id AS stored,
                (SELECT COUNT(*) FROM snapshots s WHERE s.run_id=j.run_id) AS snapshot_count,
                (SELECT COUNT(*) FROM llm_usage u WHERE u.run_id=j.run_id) AS recorded_calls,
                (SELECT COALESCE(SUM(u.cost_usd),0) FROM llm_usage u WHERE u.run_id=j.run_id) AS tracked_usd
                FROM analysis_jobs j LEFT JOIN runs r ON r.run_id=j.run_id
                {where} ORDER BY j.created_at DESC, j.rowid DESC LIMIT ?
                """, (*args, limit)).fetchall()
            out = []
            for row in rows:
                job = {**json.loads(row["launch_json"]), **{k: row[k] for k in (
                    "run_id", "state", "created_at", "updated_at", "started_at", "finished_at", "stage",
                    "cancel_requested_at", "error_code", "error_message", "snapshot_count", "recorded_calls", "tracked_usd")}}
                if row["stored"] and job["state"] in ACTIVE:
                    job["state"] = _saved_state(conn, row["run_id"])
                job["billing_uncertain"] = bool(row["billing_uncertain"])
                job["report_url"] = f"/run/{row['run_id']}" if row["stored"] else None
                if run_id:
                    job["snapshot_ids"] = [r[0] for r in conn.execute(
                        "SELECT id FROM snapshots WHERE run_id=? ORDER BY id LIMIT 100", (row["run_id"],))]
                    from api.queries import telemetry_summary, usage_rows

                    if telemetry := telemetry_summary(usage_rows(run_id)):
                        job["telemetry"] = telemetry
                out.append(job)
            return out
    except store.MissingDatabase:
        return []


def get(run_id):
    return next(iter(summaries(run_id=run_id)), None)
