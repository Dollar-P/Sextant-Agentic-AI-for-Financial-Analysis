"""Template source plugin.

`run(params, ctx)` gets `params` already validated against input_schema (agent arguments) merged with the
resolved params_schema defaults. Never raise: return SourceResult(error=...). Keep `data` compact (core trims it to
payload_max_bytes). Return data + provenance only: core builds the LLM-facing envelope {"as_of", "data"}.
`ctx` is the core source context (shared cached fetchers; P2) and may be None in unit tests.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from core.contracts import Provenance, SourceResult
from core.stats import rnum


async def run(params: dict[str, Any], ctx: Any) -> SourceResult:
    now = datetime.now(timezone.utc)
    prov = Provenance(source_id="example", url=None, fetched_at=now, as_of=now, params=params,
                      point_in_time=False)
    try:
        value = 1234.5678                      # fetch + summarise here
        return SourceResult(data={"ticker": params["ticker"], "value": rnum(value)}, provenance=prov)
    except Exception as e:  # noqa: BLE001 - tools must not raise to the agent
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
