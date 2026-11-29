from core.data.research import run_capability


async def run(params, ctx):
    return await run_capability("get_insider_transactions", "fundamental", params, ctx)
