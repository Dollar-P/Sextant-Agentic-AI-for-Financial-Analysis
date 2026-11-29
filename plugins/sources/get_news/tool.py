"""get_news: ported from Funny Oracle mcp_server/server.py (limit clamped to 1..10, trimmed to the size budget)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Any

from core.asset import normalize
from core.contracts import Provenance, SourceResult


def _size(obj) -> int:
    return len(json.dumps(obj, separators=(",", ":"), default=str))


def _newest(items: list[dict]) -> datetime | None:
    out = []
    for it in items:
        try:
            out.append(datetime.fromisoformat(str(it.get("date")).replace("Z", "+00:00")))
        except ValueError:
            continue
    return max(out) if out else None


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    t = normalize(params["ticker"])
    prov = Provenance(source_id="yfinance", url=f"https://finance.yahoo.com/quote/{t}/news", fetched_at=now,
                      params=params, point_in_time=False)
    try:
        limit = max(1, min(int(params["limit"]), 10))
        items = await asyncio.to_thread(ctx.data.fetch_news, t, limit)
        out = {"ticker": t, "items": items}
        while _size(out) > ctx.budget and len(out["items"]) > 1:
            out["items"] = out["items"][:-1]
        out["count"] = len(out["items"])
        prov.as_of = _newest(out["items"])
        return SourceResult(data=out, provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
