"""API test fixtures: a throwaway DB seeded by offline mock pipeline runs (recorded fixtures, no network, no model).

Seeded runs: NVDA swing 1M (mock), BTC-USD scalp 15m (mock), GC=F swing 1M retagged "legacy", and one NVDA swing 1W
re-tagged as a headline run (tags []) with evaluations, so headline vs excluded behaviour can be checked.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import anyio
import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "sources"


@pytest.fixture(scope="session")
def api_db(tmp_path_factory):
    import core.data as data
    from core.data.fixture_transport import FixtureTransport
    from core.pipeline import run_pipeline
    from core.store import connect
    from evaluation.evaluator import write_evaluations

    db = tmp_path_factory.mktemp("apidb") / "api.db"
    old_db = os.environ.get("SEXTANT_DB")
    os.environ["SEXTANT_DB"] = str(db)
    os.environ["MOCK_SPEED"] = "0"
    os.environ.pop("FRED_API_KEY", None)
    old_t = data.set_transport(FixtureTransport(FIXTURES))
    ids = {}
    try:
        for key, (t, p, h) in {"nvda": ("NVDA", "swing_default", "1M"), "btc": ("BTC-USD", "scalp_default", "15m"),
                               "gold": ("GC=F", "swing_default", "1M"), "head": ("NVDA", "swing_default", "1W")}.items():
            ctx = anyio.run(lambda: run_pipeline(p, t, h, provider="mock", seed=7))
            ids[key] = ctx.run_id
        with connect() as conn:
            conn.execute("UPDATE runs SET tags_json = ? WHERE run_id = ?", (json.dumps(["legacy"]), ids["gold"]))
            conn.execute("UPDATE runs SET tags_json = '[]' WHERE run_id = ?", (ids["head"],))
        write_evaluations(ids["head"], 999.0, datetime.now(timezone.utc))
        write_evaluations(ids["gold"], 4000.0, datetime.now(timezone.utc))
    finally:
        data.set_transport(old_t)
    yield {"path": db, "ids": ids}
    if old_db is None:
        os.environ.pop("SEXTANT_DB", None)
    else:
        os.environ["SEXTANT_DB"] = old_db


@pytest.fixture()
def client(api_db, monkeypatch):
    from fastapi.testclient import TestClient

    import api.runs as runs_mod
    from api.main import app
    from api.routes import market

    monkeypatch.setenv("SEXTANT_DB", str(api_db["path"]))
    monkeypatch.setenv("MOCK_SPEED", "0")
    monkeypatch.setattr(market, "remote_search", lambda q, limit=8: [])
    runs_mod.MANAGER = runs_mod.RunManager(max_concurrent=2)
    with TestClient(app) as c:
        yield c
    for r in runs_mod.MANAGER.active():
        if hasattr(r.task, "join"):
            r.task.join(timeout=30)


def read_sse(client, run_id, headers=None, after=None):
    """Consume the whole SSE stream → list of (event, id, data dict) (Funny Oracle api/tests/test_api.py)."""
    url = f"/api/runs/{run_id}/events" + (f"?after={after}" if after else "")
    out, ev, eid, data = [], None, None, []
    with client.stream("GET", url, headers=headers or {}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith(":"):
                continue
            if not line:
                if data:
                    out.append((ev, eid, json.loads("\n".join(data))))
                ev, eid, data = None, None, []
                continue
            k, _, v = line.partition(":")
            v = v[1:] if v.startswith(" ") else v
            if k == "event":
                ev = v
            elif k == "id":
                eid = v
            elif k == "data":
                data.append(v)
    return out
