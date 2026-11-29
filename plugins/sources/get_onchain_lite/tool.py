"""get_onchain_lite: ported from Funny Oracle mcp_server/server.py (data_sources.fetch_onchain_lite)."""
from __future__ import annotations

import asyncio
from typing import Any

from core.asset import coingecko_id
from core.contracts import Provenance, SourceResult


async def run(params: dict[str, Any], ctx) -> SourceResult:
    now = ctx.now()
    cid = coingecko_id(params["coin"])
    prov = Provenance(source_id="coingecko", url=f"https://www.coingecko.com/en/coins/{cid}", fetched_at=now,
                      as_of=now, params=params, point_in_time=False)
    try:
        return SourceResult(data=await asyncio.to_thread(ctx.data.fetch_onchain_lite, params["coin"]), provenance=prov)
    except Exception as e:  # noqa: BLE001
        return SourceResult(error=f"{type(e).__name__}: {e}"[:300], provenance=prov)
