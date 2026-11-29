"""fetch_url: page text via trafilatura, public http(s) hosts only (assert_public_url at every redirect)."""
from __future__ import annotations

import asyncio
from typing import Any

from core.contracts import Provenance, SourceResult


async def run(params: dict[str, Any], ctx) -> SourceResult:
    from core.data import web

    now = ctx.now()
    prov = Provenance(source_id="fetch_url", url=params.get("url"), fetched_at=now, as_of=now, params=params,
                      point_in_time=False)
    try:
        data = await asyncio.to_thread(web.fetch_url, params["url"], params["max_chars"])
        prov.url = data.get("url") or prov.url
        return SourceResult(data=data, provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
