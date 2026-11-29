"""Evaluation (headline report per docs/evaluation_plan_v2.md) and experiments. Read-only except the evaluate trigger."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from api import queries

router = APIRouter()


@router.get("/evaluation")
def evaluation(experiment: int | None = None):
    """Headline report (mock, legacy and smoke runs excluded; counts shown) + pending primary forecasts."""
    from core.config import load_settings
    from evaluation.report import build_report

    rep = build_report(experiment)
    s = load_settings().evaluation
    return {"report": rep, "min_n": s.min_n, "excluded_by_tag": queries.excluded_counts(experiment),
            "pending": queries.pending_forecasts(experiment=experiment)}


@router.post("/evaluation/refresh")
async def refresh(max_runs: int = 50):
    """Evaluate due forecasts (fetches actual prices; writes evaluations). Mock runs are never evaluated.
    Refused while the server uses recorded fixtures: those are not real prices at the target time."""
    import os

    import core.data as data
    from core.data.fixture_transport import FixtureTransport
    from evaluation.evaluator import evaluate_due

    if os.environ.get("SEXTANT_FIXTURES") or isinstance(data.transport(), FixtureTransport):
        raise HTTPException(409, "offline mode (recorded fixtures): actual prices would not be real; not evaluating")

    n = await asyncio.to_thread(evaluate_due, max_runs)
    return {"evaluated_runs": n}


@router.get("/evaluation/reports")
def reports(experiment: int | None = None):
    return {"reports": queries.saved_reports(experiment)}


@router.get("/evaluation/reports/{rid}")
def report(rid: int):
    r = queries.saved_report(rid)
    if r is None:
        raise HTTPException(404, f"report {rid} not found")
    return r


@router.get("/experiments")
def experiments():
    return {"experiments": queries.list_experiments()}


@router.get("/experiments/{eid}")
def experiment(eid: int):
    e = queries.experiment(eid)
    if e is None:
        raise HTTPException(404, f"experiment {eid} not found")
    return e


@router.get("/experiments/{a}/diff/{b}")
def diff(a: int, b: int):
    d = queries.diff_experiments(a, b)
    if d is None:
        raise HTTPException(404, "experiment not found")
    return d
