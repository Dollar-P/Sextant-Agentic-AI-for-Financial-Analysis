"""Sextant API (FastAPI): REST + SSE for the research UI.

    uvicorn api.main:app --port 8000            # serves web/dist too, once built

GET/HEAD requests use core.store.readonly_scope(). Real execution requires the dedicated loopback launcher.
Research and education only. Not investment advice.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
if os.environ.get("SEXTANT_OFFLINE") == "1":            # recorded fixtures instead of live market data
    os.environ.setdefault("SEXTANT_FIXTURES", str(ROOT / "tests" / "fixtures" / "sources"))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from core import store  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

READ_METHODS = {"GET", "HEAD", "OPTIONS"}


class ReadOnlyGets:
    """Pure ASGI middleware: GET/HEAD/OPTIONS requests run in core.store.readonly_scope() (same task, so the context
    reaches sync handlers in the thread pool and asyncio.to_thread calls)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in READ_METHODS:
            with store.readonly_scope():
                await self.app(scope, receive, send)
        else:
            await self.app(scope, receive, send)


def create_app(execution=None) -> FastAPI:
    from api.analysis import Analysis
    from api.routes import analysis, config, evaluation, market, prompts, runs
    from core import data

    # Also cover processes that imported core.data before the API loaded its environment.
    if (fixtures := os.environ.get("SEXTANT_FIXTURES")) and data.transport().name == "live":
        from core.data.fixture_transport import FixtureTransport

        data.set_transport(FixtureTransport(fixtures))

    execution = execution or Analysis()
    app = FastAPI(title="Sextant API", version="0.1", lifespan=execution.lifespan,
                  description="Analyse, forecast, measure against baselines. Not investment advice.")
    app.state.analysis = execution
    for r in (runs.router, evaluation.router, prompts.router, config.router, market.router, analysis.router):
        app.include_router(r, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"ok": True, "runs": "managed profiles" if execution.ready else "mock only", "db": str(store.db_path().name),
                "offline": data.transport().name != "live",
                "disclaimer": "Research and education only. Not investment advice."}

    dist = ROOT / "web" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            f = dist / path
            if path and f.is_file() and dist in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")       # client-side routes

    return app


fastapi_app = create_app()
app = ReadOnlyGets(fastapi_app)
