"""Local lifecycle for previews and worker handoff. SQLite is the admission authority."""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from api import analysis_jobs as jobs
from api.analysis_profiles import AnalysisError, Launch, Selection, enabled, resolve
from api.market_data import data_mode
from api.runs import manager
from core import cost
from core.agents import pinned_prompts
from core.execution_lock import execution_owner
from core.llm import LLM
from core.llm.gateway import ExecutionStopped
from core.pipeline import run_pipeline

log = logging.getLogger(__name__)
PREVIEW_SECONDS = 300
PREVIEW_LIMIT = 64
STOP_REASONS = {
    "cancelled": "Analysis stopped before the next call or stage.",
    "billing_uncertain": "The provider response could not be accounted for. Check provider billing before trying again.",
    "provider_unavailable": "The provider rejected a request. Check the configured profile, credentials and quota.",
    "model_mismatch": "The local server returned a different model from the confirmed profile.",
    "preview_changed": "The accepted configuration or budget changed before analysis could start.",
}


class Analysis:
    def __init__(self, *, local_launcher=False, fake_llm=None):
        self.local_launcher = local_launcher
        self.fake_llm = fake_llm
        self.ready = False
        self.previews: dict[str, tuple[float, Selection, Launch]] = {}
        self.workers = {}

    @property
    def fixture_test(self) -> bool:
        return self.fake_llm is not None

    @asynccontextmanager
    async def lifespan(self, app):
        configured = self.local_launcher and enabled("SEXTANT_ANALYSIS_ENABLE")
        if not configured or (data_mode() != "live" and not self.fixture_test):
            yield
            return
        with execution_owner():
            backup = jobs.migrate()
            if backup:
                log.warning("Backed up the database before the analysis migration to %s", backup)
            jobs.recover()
            self.ready = True
            try:
                yield
            finally:
                self.ready = False
                for run_id in list(self.workers):
                    jobs.cancel(run_id)
                while any(thread.is_alive() for thread in self.workers.values()):
                    await asyncio.sleep(.1)

    def preview(self, selection: Selection) -> dict:
        launch = resolve(selection, self.ready, self.fixture_test)
        start = time.monotonic()
        self.previews = {key: item for key, item in self.previews.items() if item[0] > start}
        if len(self.previews) >= PREVIEW_LIMIT:
            self.previews.pop(next(iter(self.previews)))
        preview_id = uuid.uuid4().hex
        self.previews[preview_id] = (start + PREVIEW_SECONDS, selection, launch)
        return {**launch.terms, "preview_id": preview_id, "expires_in_seconds": PREVIEW_SECONDS,
                "requires_confirmation": True}

    def submit(self, preview_id: str, request_id: str) -> str:
        if existing := jobs.existing_request(request_id, preview_id):
            return existing
        entry = self.previews.get(preview_id)
        if not entry or entry[0] <= time.monotonic():
            raise AnalysisError(409, "preview_expired", "This preview expired. Review the current terms again.")
        _, selection, quoted = entry
        current = resolve(selection, self.ready, self.fixture_test)
        if current.fingerprint != quoted.fingerprint:
            raise AnalysisError(409, "preview_changed", "The analysis terms changed. Review a new preview.")
        if not current.terms["budget_ok"]:
            raise AnalysisError(409, "budget_exceeded", "The estimated run exceeds the current budget or run threshold.")
        run_id, created = jobs.admission(current, preview_id, request_id, uuid.uuid4().hex)
        if created:
            # The event buffer never owns admission. Status can be retrieved even when starting it fails.
            self.workers = {k: t for k, t in self.workers.items() if t.is_alive()}
            try:
                run = manager().start_worker("analysis", current.terms,
                                             lambda run, emit: self.execute(run, emit, selection, current), run_id)
                self.workers[run_id] = run.task
            except Exception:
                log.exception("could not start analysis worker")
                jobs.finish(run_id, "failed", "worker_unavailable", "The worker could not start.")
        return run_id

    async def execute(self, run, emit, selection: Selection, launch: Launch):
        run_id = run.run_id
        terms = launch.terms
        if not jobs.start(run_id):
            return
        paid = terms["provider"] == "gemini"
        guard = cost.BudgetGuard(run_cap_usd=terms["stop_usd"], basis=terms["budget_basis"])
        guard.run_id = run_id

        def checkpoint():
            if jobs.cancellation_requested(run_id):
                raise ExecutionStopped("cancelled")

        def before_call():
            checkpoint()
            if paid:
                guard.check_call()
            if not jobs.begin_call(run_id, paid):
                raise ExecutionStopped("cancelled")

        def after_call(accounted):
            if paid:
                jobs.call_state(run_id, False, accounted)
            if accounted:
                checkpoint()

        async def events(event):
            event = dict(event)
            kind = event["type"]
            if kind == "stage":
                jobs.stage(run_id, event["name"])
            elif kind == "error":
                if event.get("fatal"):
                    return  # the worker publishes a safe terminal event after durable finalization
                event["message"] = "A nonessential stage did not finish."
            elif kind == "agent_failed":
                event["detail"] = "The analyst did not return a usable report."
            elif kind == "tool_result" and event.get("error"):
                event["error"] = "A source did not supply usable data."
            elif kind == "run_done":
                jobs.finish(run_id, "completed")
            await emit(event)

        state, code, message = "failed", "analysis_failed", "Analysis stopped before a report could be saved."
        try:
            checkpoint()
            current = resolve(selection, self.ready, self.fixture_test)
            if current.fingerprint != launch.fingerprint or not current.terms["budget_ok"]:
                raise ExecutionStopped("preview_changed")
            factory = self.fake_llm or LLM
            llm = factory(terms["provider"], guard=guard, think_preset=terms["think_preset"],
                          temperature=launch.settings.temperature, before_call=before_call,
                          after_call=after_call)
            with pinned_prompts(launch.prompts):
                await run_pipeline(launch.pipeline, terms["ticker"], terms["horizon"], models=terms["models"], llm=llm,
                                   settings=launch.settings, registry=launch.registry, run_id=run_id, on_event=events,
                                   checkpoint=checkpoint, source="api-managed",
                                   data_profile=selection.data_profile, data_config=launch.data_config,
                                   tags=["smoke"] if terms["purpose"] == "smoke" else None)
            state, code, message = "completed", None, None
        except ExecutionStopped as exc:
            code = str(exc) if str(exc) in STOP_REASONS else "analysis_failed"
            state = "cancelled" if code == "cancelled" else "failed"
            message = STOP_REASONS.get(code, message)
        except cost.BudgetExceeded:
            code, message = "budget_exceeded", "The spending limit was reached before another call could start."
        except Exception as exc:
            log.warning("analysis %s stopped (%s)", run_id, type(exc).__name__)
        jobs.finish(run_id, state, code, message)
        if not jobs.get(run_id)["report_url"]:
            await emit({"type": "error", "fatal": True, "kind": code, "message": message})
