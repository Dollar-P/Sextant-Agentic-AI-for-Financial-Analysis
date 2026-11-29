"""get_fundamentals: ported from Funny Oracle mcp_server/server.py (data_sources.fetch_fundamentals)."""
from __future__ import annotations

import asyncio
from typing import Any

from core.asset import normalize
from core.contracts import Provenance, SourceResult


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    t = normalize(params["ticker"])
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{t}/key-statistics",
                      fetched_at=now, as_of=now, params=params, point_in_time=False)
    try:
        return SourceResult(data=await asyncio.to_thread(ctx.data.fetch_fundamentals, t), provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
