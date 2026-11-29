"""Run events, ported from Funny Oracle `core/events.py`.

    async def on_event(ev: dict) -> None: ...

Every event is a plain dict: {"type", "run_id", "ts" (epoch ms), "seq", ...payload}.
With on_event=None nothing is emitted. A failing callback is logged and never breaks the run.

Changes vs Funny Oracle (ARCHITECTURE §10): `quant` → `forecast` (adds baselines); new `feature_done`,
`check_flag`; stage names follow the pipeline stage types.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable

log = logging.getLogger(__name__)

OnEvent = Callable[[dict], Awaitable[None]]

EVENT_TYPES = (
    "run_started", "stage", "agent_started", "tool_call", "tool_result", "agent_tools", "search", "news_state", "news_brief",
    "agent_done", "agent_failed", "aggregate", "debate_turn", "judge", "forecast", "cost_update",
    "feature_done", "check_flag", "run_done", "error",
)
STAGES = ("resolve_asset", "budget_check", "price_and_sigma", "data_quality", "news", "analysts", "aggregate",
          "debate", "judge", "forecast", "record", "done")


def now_ms() -> int:
    return int(time.time() * 1000)


class EventSink:
    def __init__(self, on_event: OnEvent | None = None, run_id: str | None = None):
        self.on_event = on_event
        self.run_id = run_id
        self.seq = 0

    @property
    def enabled(self) -> bool:
        return self.on_event is not None

    async def emit(self, type_: str, **payload: Any) -> None:
        if self.on_event is None:
            return
        if type_ not in EVENT_TYPES:
            raise ValueError(f"unknown event type {type_!r}")
        self.seq += 1
        ev = {"type": type_, "run_id": self.run_id, "ts": now_ms(), "seq": self.seq, **payload}
        try:
            await self.on_event(ev)
        except Exception:  # a broken subscriber must never kill the run
            log.exception("on_event callback failed for %s", type_)


NULL_SINK = EventSink(None)
