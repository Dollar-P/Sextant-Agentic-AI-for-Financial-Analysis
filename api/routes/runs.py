"""Runs: start (mock only), history and detail from the DB, live SSE events, replay of stored runs, snapshots."""
from __future__ import annotations

import base64
import binascii
import json
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sse_starlette.sse import EventSourceResponse, ServerSentEvent

from api import mock_runner, queries
from api.runs import TooManyRuns, manager

router = APIRouter()


class RunRequest(BaseModel):
    """Mock runs only (P5): there is deliberately no provider or model field, and unknown fields are refused."""
    model_config = ConfigDict(extra="forbid")
    ticker: str
    mode: str = "swing"
    horizon: str = "1M"
    pipeline: str | None = None
    seed: int | None = None
    data_profile: str | None = Field(default=None, max_length=40)


def _validate(req: RunRequest) -> str:
    from core.config import load_pipelines, load_settings
    from core.registry import default_registry

    if req.data_profile is not None:
        from core.data.providers import configuration

        if req.data_profile not in configuration().profiles:
            raise HTTPException(422, "Unknown research data profile.")
    s = load_settings()
    if req.mode not in s.horizons:
        raise HTTPException(422, f"mode must be one of {list(s.horizons)}")
    if req.horizon not in s.horizons[req.mode]:
        raise HTTPException(422, f"horizon for {req.mode} must be one of {list(s.horizons[req.mode])}")
    pid = req.pipeline or f"{req.mode}_default"
    pipes = load_pipelines(stage_plugins=set(default_registry().plugins["stage"]))
    if pid not in pipes:
        raise HTTPException(422, f"unknown pipeline {pid!r} (have {sorted(pipes)})")
    if pipes[pid].mode != req.mode:
        raise HTTPException(422, f"pipeline {pid!r} is a {pipes[pid].mode} pipeline")
    if not req.ticker.strip():
        raise HTTPException(422, "ticker is required")
    return pid


@router.post("/runs")
async def start_run(req: RunRequest):
    pid = _validate(req)
    m = manager()
    try:
        m.ensure_capacity(1)
    except TooManyRuns as e:
        raise HTTPException(429, str(e))
    run = m.start_pipeline({"pipeline": pid, "ticker": req.ticker.strip(), "horizon": req.horizon,
                            "seed": req.seed, "provider": "mock", "data_profile": req.data_profile})
    return {"run_id": run.run_id, "provider": "mock"}


@router.get("/runs")
def list_runs(limit: int = Query(100, ge=1, le=1000), ticker: str | None = Query(None, max_length=32),
              mode: Literal["swing", "scalp"] | None = None, experiment: int | None = Query(None, ge=1),
              tag: str | None = Query(None, max_length=64), headline_only: bool = False,
              horizon: str | None = Query(None, max_length=10),
              provider: Literal["openai_compat", "local", "gemini", "claude", "mock", "unknown"] | None = None,
              date_from: date | None = None, date_to: date | None = None,
              outcome: Literal["evaluated", "pending", "unavailable"] | None = None,
              cursor: str | None = Query(None, max_length=160)):
    from core.config import load_settings
    from api.routes.market import _symbol

    if ticker and ticker.strip():
        _symbol(ticker)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "The start date must be on or before the end date.")
    if horizon:
        modes = load_settings().horizons
        valid = modes[mode] if mode in modes else {h for group in modes.values() for h in group}
        if horizon not in valid:
            raise HTTPException(422, "The horizon is unavailable for the selected mode.")
    start = None
    if cursor:
        try:
            created, row_id = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if not isinstance(created, str) or type(row_id) is not int or not 0 < row_id < 2**63:
                raise ValueError("Invalid cursor tuple")
            datetime.fromisoformat(created)
            start = (created, row_id)
        except (TypeError, ValueError, binascii.Error):
            raise HTTPException(422, "Invalid history cursor.") from None
    page = queries.list_runs(limit + 1, ticker, mode, experiment, tag, headline_only, horizon=horizon,
                             provider="openai_compat" if provider == "local" else provider,
                             date_from=date_from.isoformat() if date_from else None,
                             date_to=date_to.isoformat() if date_to else None, outcome=outcome, cursor=start)
    next_cursor = None
    if len(page) > limit:
        page = page[:limit]
        last = page[-1]
        next_cursor = base64.urlsafe_b64encode(json.dumps([last["created_at"], last["id"]]).encode()).decode()
    for row in page:
        row.pop("id")
    return {"runs": page, "active": [r.summary() for r in manager().active()], "next_cursor": next_cursor}


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    from api.analysis_jobs import get

    d = queries.run_detail(run_id)
    live = manager().get(run_id)
    job = get(run_id)
    if d is None and live is None and job is None:
        raise HTTPException(404, f"run {run_id} not found")
    return {**(d or {}), "live": live.summary() if live else None, **({"job": job} if job else {})}


@router.get("/runs/{run_id}/export")
def export_run(run_id: str):
    from fastapi.responses import Response

    from api.portable import export

    archive = export(run_id)
    if archive is None:
        raise HTTPException(404, "A saved run is required for export.")
    return Response(archive, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="sextant-{run_id}.zip"',
        "Cache-Control": "no-store",
    })


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, after: int = 0):
    run = manager().get(run_id)
    if run is None:
        raise HTTPException(404, "unknown live run (the server may have restarted); stored runs can be replayed")
    last = request.headers.get("last-event-id")
    start = max(after, int(last) if last and last.isdigit() else 0)

    async def gen():
        async for ev in run.stream(start):
            if await request.is_disconnected():
                break
            yield ServerSentEvent(data=json.dumps(ev, default=str), event=ev["type"], id=str(ev["seq"]))

    return EventSourceResponse(gen(), ping=15, headers={"X-Accel-Buffering": "no"})


@router.post("/runs/{run_id}/replay")
async def replay(run_id: str):
    """Replay a stored run as a live event stream (MockRunner): no model, no cost, nothing written."""
    if queries.one("SELECT run_id FROM runs WHERE run_id = ?", (run_id,)) is None:
        raise HTTPException(404, f"run {run_id} not found")
    m = manager()
    try:
        m.ensure_capacity(1)
    except TooManyRuns as e:
        raise HTTPException(429, str(e))

    async def body(run):
        await mock_runner.play(run, run_id)

    run = m.start_replay({"replay_of": run_id}, body)
    return {"run_id": run.run_id, "replay_of": run_id}


@router.get("/snapshots/{sid}")
def get_snapshot(sid: int):
    s = queries.snapshot(sid)
    if s is None:
        raise HTTPException(404, f"snapshot {sid} not found")
    return s
