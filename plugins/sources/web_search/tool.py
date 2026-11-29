"""web_search: Bing News RSS → Google News RSS → DuckDuckGo (core/data/web.py, ported from Funny Oracle)."""
from __future__ import annotations

import asyncio
from typing import Any

from core.contracts import Provenance, SourceResult


async def run(params: dict[str, Any], ctx) -> SourceResult:
    from core.data import web

    now = ctx.now()
    prov = Provenance(source_id="web_search", url=None, fetched_at=now, as_of=now, params=params, point_in_time=False)
    try:
        data = await asyncio.to_thread(web.web_search, params["query"], params["limit"])
        prov.source_id = f"web_search:{data.get('provider')}"
        return SourceResult(data=data, provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
