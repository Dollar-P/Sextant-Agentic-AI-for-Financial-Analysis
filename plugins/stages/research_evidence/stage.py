"""Fetch one small, replayable evidence page per selected domain."""
import asyncio

from core.contracts import Provenance
from core.sources import size

TOOLS = {
    "technical": "get_market_structure",
    "fundamental": "get_financial_ratios",
    "macro": "get_macro_regime",
    "news": "get_event_timeline",
}


async def run(ctx, params):
    if not ctx.data_domains:
        return
    executor = ctx.agent_executor("shared_evidence")
    available = {tool.name for tool in await executor.list_tools()}

    async def prepare(domain):
        tool = TOOLS[domain]
        if tool not in available:
            return domain, {"unavailable": "unsupported_for_asset_or_cutoff"}
        envelope, call = await executor.call(tool, {"ticker": ctx.ticker, "limit": 4})
        if call.error:
            return domain, {"unavailable": call.error}
        if call.snapshot_id is not None:
            ctx.stage_snapshots[f"shared_{domain}"] = call.snapshot_id
        data = envelope["data"]
        block = {"tool": tool, "snapshot": call.snapshot_id, "items": [], "unavailable": data["unavailable"]}
        for item in data["items"]:
            trial = {**block, "items": [*block["items"], item]}
            if size(trial) <= 1000:
                block = trial
        if len(block["items"]) < len(data["items"]) or data["next_offset"] is not None:
            block["additional_evidence"] = True
        return domain, block

    blocks = await asyncio.gather(*(prepare(domain) for domain in ctx.data_domains))
    ctx.shared_evidence.update(blocks)
    for domain, block in blocks:
        unavailable = block.get("unavailable") or {}
        codes = unavailable.items() if isinstance(unavailable, dict) else [("routing", unavailable)]
        for provider, reason in codes:
            flag = f"provider:{domain}:{provider}:{reason}"
            ctx.degraded.append(flag)
            await ctx.events.emit("check_flag", check="provider_coverage", flag=flag)
    ctx.snapshot("shared_evidence", "research_evidence", {"profile": ctx.data_profile},
                 {"as_of": ctx.now.isoformat(), "data": ctx.shared_evidence},
                 Provenance(source_id="research_providers", fetched_at=ctx.now, as_of=ctx.as_of,
                            point_in_time=ctx.as_of is not None))
