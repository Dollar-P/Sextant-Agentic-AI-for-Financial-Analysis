from core.data.research import run_capability


async def run(params, ctx):
    return await run_capability("get_event_timeline", "news", params, ctx)
