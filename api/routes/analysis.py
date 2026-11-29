"""Configuration, consent and durable status for real analysis."""
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, field_validator

from api import analysis_jobs as jobs
from api.analysis_profiles import AnalysisError, Selection, choices
from api.routes.market import _symbol
from api.runs import manager

router = APIRouter(prefix="/analysis")


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: UUID
    confirmed: Literal[True]
    request_id: UUID

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value):
        if value is not True:
            raise ValueError("explicit confirmation is required")
        return value


def _local(request: Request):
    def loopback(host):
        if host == "localhost":
            return True
        try:
            return ip_address(host).is_loopback
        except ValueError:
            return False

    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    try:
        parsed = urlsplit(f"http://{host}")
        allowed = (request.client and loopback(request.client.host) and loopback(parsed.hostname or "")
                   and not parsed.username and not parsed.password and not parsed.path
                   and not parsed.query and not parsed.fragment and origin == f"http://{host}")
    except ValueError:
        allowed = False
    if not allowed or any(h in request.headers for h in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto")):
        raise HTTPException(403, {"code": "local_origin_required", "message": "Open Sextant from its loopback URL."})


def _call(fn, *args):
    try:
        return fn(*args)
    except AnalysisError as exc:
        raise HTTPException(exc.status, {"code": exc.code, "message": str(exc)}) from exc


@router.get("/options")
def options(request: Request):
    service = request.app.state.analysis
    return _call(choices, service.ready, service.fixture_test)


@router.post("/preview")
async def preview(selection: Selection, request: Request):
    _local(request)
    return _call(request.app.state.analysis.preview, selection)


@router.post("/jobs", status_code=202)
async def submit(confirmation: Confirmation, request: Request):
    _local(request)
    service = request.app.state.analysis
    run_id = _call(service.submit, confirmation.preview_id.hex, confirmation.request_id.hex)
    return {"run_id": run_id, "status": jobs.get(run_id)["state"], "status_url": f"/api/analysis/jobs/{run_id}",
            "events_url": f"/api/runs/{run_id}/events"}


@router.get("/jobs")
def list_jobs(ticker: str | None = None, limit: int = Query(20, ge=1, le=100),
              state: Literal["queued", "running", "completed", "partial", "failed", "cancelled", "interrupted"] | None = None):
    return {"jobs": jobs.summaries(ticker=_symbol(ticker) if ticker else None, state=state, limit=limit)}


@router.get("/jobs/{run_id}")
def job(run_id: str):
    if result := jobs.get(run_id):
        return {**result, "events_available": manager().get(run_id) is not None}
    raise HTTPException(404, "Analysis job not found.")


@router.post("/jobs/{run_id}/cancel")
async def cancel(run_id: str, request: Request):
    _local(request)
    result = job(run_id)
    if request.app.state.analysis.ready and result["state"] in jobs.ACTIVE:
        jobs.cancel(run_id)
        return job(run_id)
    return result
