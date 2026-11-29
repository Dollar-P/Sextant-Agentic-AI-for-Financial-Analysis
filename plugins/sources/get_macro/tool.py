"""get_macro: ported from Funny Oracle mcp_server/server.py (data_sources.fetch_macro).
Provenance URL is the key-free FRED site, never the API URL (which carries the key)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from core.contracts import Provenance, SourceResult


def _latest(data: dict) -> datetime | None:
    dates = [v["date"] for v in data.values() if isinstance(v, dict) and v.get("date")]
    return datetime.fromisoformat(max(dates)).replace(tzinfo=timezone.utc) if dates else None


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    prov = Provenance(source_id="fred+yfinance", url="https://fred.stlouisfed.org/", fetched_at=now, params=params,
                      point_in_time=False)
    try:
        data = await asyncio.to_thread(ctx.data.fetch_macro)
        prov.as_of = _latest(data)
        return SourceResult(data=data, provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
