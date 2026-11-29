"""RunManager (ported from Funny Oracle api/runs.py, duels removed): runs as background tasks, one event buffer and
any number of SSE subscribers per run.

- Pipeline runs (`start_pipeline`) execute `core.pipeline.run_pipeline` in a worker thread with its own event loop
  (isolates blocking market-data work); events are marshalled back to the server loop.
- Replays (`start_replay`, api/mock_runner.py) are plain asyncio tasks on the server loop.
- Every event is buffered, so late subscribers and reloads replay from any `seq` (SSE `Last-Event-ID`). A run keeps
  going if every subscriber disconnects.

The legacy start method is mock-only. Managed real work must be admitted before attaching a worker.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

from core.events import now_ms

log = logging.getLogger(__name__)

KEEP_FINISHED = 50


class TooManyRuns(RuntimeError):
    pass


@dataclass
class Run:
    run_id: str
    kind: str                       # pipeline | replay
    params: dict[str, Any]
    created: float = field(default_factory=time.time)
    events: list[dict] = field(default_factory=list)
    done: bool = False
    task: Any = None
    experiment_id: int | None = None
    error: str | None = None
    _cond: asyncio.Condition = field(default_factory=asyncio.Condition)

    async def push(self, ev: dict) -> None:
        ev = dict(ev)
        ev["run_id"] = self.run_id
        ev["seq"] = len(self.events) + 1                 # the buffer numbers events, so SSE ids are gap-free
        ev.setdefault("ts", now_ms())
        self.events.append(ev)
        if ev["type"] == "run_done":
            self.experiment_id = ev.get("experiment_id")
        elif ev["type"] == "error" and ev.get("fatal"):
            self.error = ev.get("message")
        async with self._cond:
            self._cond.notify_all()

    async def finish(self) -> None:
        self.done = True
        async with self._cond:
            self._cond.notify_all()

    async def stream(self, after_seq: int = 0) -> AsyncIterator[dict]:
        i = max(0, after_seq)
        while True:
            while i < len(self.events):
                yield self.events[i]
                i += 1
            if self.done:
                return
            async with self._cond:
                if i >= len(self.events) and not self.done:
                    await self._cond.wait()

    def summary(self) -> dict:
        return {"run_id": self.run_id, "kind": self.kind, "done": self.done, "events": len(self.events),
                "experiment_id": self.experiment_id, "error": self.error, "params": self.params}


class RunManager:
    def __init__(self, max_concurrent: int | None = None):
        self.runs: dict[str, Run] = {}
        if max_concurrent is None:
            from core.config import load_settings

            max_concurrent = load_settings().api["max_concurrent_runs"]
        self.max_concurrent = max_concurrent

    def active(self) -> list[Run]:
        return [r for r in self.runs.values() if not r.done]

    def ensure_capacity(self, n: int = 1) -> None:
        if len(self.active()) + n > self.max_concurrent:
            raise TooManyRuns(f"{len(self.active())} runs in progress (max {self.max_concurrent}); try again later")

    def get(self, run_id: str) -> Run | None:
        return self.runs.get(run_id)

    def _prune(self) -> None:
        finished = sorted((r for r in self.runs.values() if r.done), key=lambda r: r.created)
        for r in finished[:-KEEP_FINISHED]:
            self.runs.pop(r.run_id, None)

    def _new(self, kind: str, params: dict, run_id: str | None = None) -> Run:
        self._prune()
        run = Run(run_id=run_id or uuid.uuid4().hex, kind=kind, params=params)
        self.runs[run.run_id] = run
        return run

    def start_replay(self, params: dict, body: Callable[[Run], Awaitable[None]]) -> Run:
        run = self._new("replay", params)

        async def main():
            try:
                await body(run)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # never leave a subscriber hanging
                log.exception("replay %s failed", run.run_id)
                await run.push({"type": "error", "message": f"{type(e).__name__}: {e}"[:300], "fatal": True})
            finally:
                await run.finish()

        run.task = asyncio.ensure_future(main())
        return run

    def start_pipeline(self, params: dict, runner: Callable[..., Awaitable[Any]] | None = None) -> Run:
        async def execute(run, on_event):
            from core.pipeline import run_pipeline

            fn = runner or run_pipeline
            profile = {"data_profile": params["data_profile"]} if params.get("data_profile") else {}
            await fn(params["pipeline"], params["ticker"], params["horizon"], provider="mock",
                     seed=params.get("seed"), on_event=on_event, run_id=run.run_id, source="api", **profile)

        return self.start_worker("pipeline", params, execute)

    def start_worker(self, kind, params, execute, run_id=None) -> Run:
        run = self._new(kind, params, run_id)
        loop = asyncio.get_running_loop()

        def push_threadsafe(ev: dict) -> None:
            asyncio.run_coroutine_threadsafe(run.push(ev), loop).result(timeout=10)

        def worker():
            async def on_event(ev):
                ev = {k: v for k, v in ev.items() if k != "seq"}   # the buffer renumbers
                await asyncio.to_thread(push_threadsafe, ev)

            try:
                asyncio.run(execute(run, on_event))
            except Exception as e:  # run_pipeline already emitted a fatal error event
                log.warning("run %s failed (%s)", run.run_id, type(e).__name__)
                if run.error is None:
                    push_threadsafe({"type": "error", "message": f"{type(e).__name__}: {e}"[:300], "fatal": True})
            finally:
                asyncio.run_coroutine_threadsafe(run.finish(), loop).result(timeout=10)

        t = threading.Thread(target=worker, name=f"run-{run.run_id[:8]}", daemon=True)
        run.task = t
        t.start()
        return run


MANAGER: RunManager | None = None


def manager() -> RunManager:
    global MANAGER
    if MANAGER is None:
        MANAGER = RunManager()
    return MANAGER
