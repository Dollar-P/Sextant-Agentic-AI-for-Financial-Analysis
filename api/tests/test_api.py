"""S8 API: runs + SSE + MockRunner, read routes, provenance, headline exclusion, read-only GETs.

Ported in part from Funny Oracle api/tests/test_api.py (SSE framing, Last-Event-ID resume, 404/422/429). No LLM,
no network (recorded fixtures), mock runs only.
"""
from __future__ import annotations

import hashlib

import pytest

from api.tests.conftest import read_sse
from core.events import EVENT_TYPES


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_lab_history_filters_and_cursor_precede_page_selection(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app
    from core.store import connect

    path = tmp_path / "history.db"
    monkeypatch.setenv("SEXTANT_DB", str(path))
    with connect() as conn:
        for rid, tags, when in (
            ("older", "[]", "2026-11-01"), ("first", "[]", "2026-11-02"), ("second", "[]", "2026-11-02"),
            ("mock-1", '["mock"]', "2026-11-03"), ("mock-2", '["mock"]', "2026-11-04"),
        ):
            conn.execute("INSERT INTO runs (run_id, created_at, ticker, asset_type, mode, horizon, target_time, status, tags_json)"
                         " VALUES (?,?,'NVDA','stock','swing','1W','2026-12-01','done',?)", (rid, when + "T00:00:00+00:00", tags))
    with TestClient(app) as c:
        params = {"headline_only": True, "limit": 1, "ticker": "nvda", "horizon": "1W", "provider": "unknown"}
        first = c.get("/api/runs", params=params).json()
        assert [r["run_id"] for r in first["runs"]] == ["second"]
        with connect() as conn:
            conn.execute("INSERT INTO runs (run_id, created_at, ticker, asset_type, mode, horizon, target_time, status, tags_json)"
                         " VALUES ('inserted','2026-11-09T00:00:00+00:00','NVDA','stock','swing','1W','2026-12-01','done','[]')")
        before = _sha(path)
        second = c.get("/api/runs", params={**params, "cursor": first["next_cursor"]}).json()
        assert [r["run_id"] for r in second["runs"]] == ["first"]
        rest = c.get("/api/runs", params={**params, "cursor": second["next_cursor"]}).json()
        assert rest["runs"][0]["run_id"] == "older" and rest["next_cursor"] is None
        mock = c.get("/api/runs", params={"tag": "mock", "provider": "mock", "date_to": "2026-11-03",
                                          "outcome": "unavailable"}).json()
        assert [r["run_id"] for r in mock["runs"]] == ["mock-1"]
        assert c.get("/api/runs?cursor=invalid").status_code == 422
        assert c.get("/api/runs?date_from=2026-11-02&date_to=2026-11-01").status_code == 422
        assert c.get("/api/runs?mode=swing&horizon=15m").status_code == 422
        assert _sha(path) == before


def test_lab_evaluation_scope_and_plugin_inventory(client, api_db):
    from core.registry import default_registry
    from evaluation.report import build_report

    first = client.get(f"/api/runs/{api_db['ids']['nvda']}").json()
    experiment = first["run"]["experiment_id"]
    scoped = client.get(f"/api/evaluation?experiment={experiment}").json()
    assert scoped["report"]["cells"] == build_report(experiment)["cells"]
    assert scoped["excluded_by_tag"]["mock"] >= 1
    assert scoped["pending"] and all(r["experiment_id"] == experiment for r in scoped["pending"])
    assert any(row["outcome_state"] == "unavailable" for row in scoped["pending"])
    missing = client.get("/api/evaluation?experiment=999999").json()
    assert missing["pending"] == [] and sum(missing["excluded_by_tag"].values()) == 0
    registry = client.get("/api/registry").json()
    assert {p["kind"] for p in registry["plugins"]} == {p.kind for p in default_registry().all()}
    assert any(p["id"] == "graham" for p in registry["method_details"])
    source = client.get("/api/plugins/source/get_macro").json()
    assert source["version"] == "1.1.0" and "swing_default" in source["pipelines"] and "macro" in source["agents"]
    assert client.get("/api/plugins/method/graham").json()["manifest"]["required_features"]
    assert client.get("/api/plugins/source/unknown").status_code == 404


def test_health(client):
    r = client.get("/api/health").json()
    assert r["ok"] and r["runs"] == "mock only" and "Not investment advice" in r["disclaimer"]


def test_mock_run_streams_a_full_run_and_is_stored(client):
    r = client.post("/api/runs", json={"ticker": "NVDA", "mode": "swing", "horizon": "1M", "seed": 5})
    assert r.status_code == 200 and r.json()["provider"] == "mock"
    rid = r.json()["run_id"]
    events = read_sse(client, rid)
    datas = [d for _, _, d in events]
    types = [d["type"] for d in datas]
    assert set(types) <= set(EVENT_TYPES)
    assert types[0] == "run_started" and types[-1] == "run_done"
    assert [e for e, _, _ in events] == types                                   # SSE `event:` = type
    assert [int(i) for _, i, _ in events] == list(range(1, len(events) + 1))    # SSE `id:` = seq, gap-free
    stages = [d["name"] for d in datas if d["type"] == "stage"]
    assert stages[0] == "price_and_sigma" and stages[-1] == "done" and "analysts" in stages and "judge" in stages
    for kind in ("agent_started", "tool_call", "tool_result", "agent_done", "aggregate", "debate_turn", "judge",
                 "forecast", "cost_update"):
        assert kind in types, kind
    assert datas[0]["mock"] is True
    fc = next(d for d in datas if d["type"] == "forecast")
    assert set(fc["baselines"]) == {"random_walk", "momentum", "sma_trend", "quant_only"}
    d = client.get(f"/api/runs/{rid}").json()
    assert d["run"]["run_id"] == rid and d["excluded_from_headline"] == ["mock"]
    assert d["run"]["elapsed_s"] > 0
    assert d["experiment"]["id"] == datas[-1]["experiment_id"]
    assert d["live"]["done"] is True


def test_reconnect_with_last_event_id_replays_the_rest(client):
    rid = client.post("/api/runs", json={"ticker": "BTC-USD", "mode": "scalp", "horizon": "15m"}).json()["run_id"]
    full = read_sse(client, rid)
    tail = read_sse(client, rid, headers={"Last-Event-ID": "5"})
    assert [int(i) for _, i, _ in tail] == list(range(6, len(full) + 1))
    assert read_sse(client, rid, after=len(full) - 1)[0][2]["type"] == "run_done"


def test_only_mock_runs_can_be_started(client):
    for extra in ({"provider": "gemini"}, {"analyst_model": "gemini-3.5-flash-lite"}, {"mock": False}):
        r = client.post("/api/runs", json={"ticker": "NVDA", **extra})
        assert r.status_code == 422, extra


def test_validation_errors_and_404(client):
    assert client.post("/api/runs", json={"ticker": "NVDA", "mode": "swing", "horizon": "15m"}).status_code == 422
    assert client.post("/api/runs", json={"ticker": "NVDA", "mode": "yolo"}).status_code == 422
    assert client.post("/api/runs", json={"ticker": "NVDA", "mode": "swing", "pipeline": "scalp_default"}).status_code == 422
    assert client.get("/api/runs/nope").status_code == 404
    assert client.get("/api/runs/nope/events").status_code == 404
    assert client.post("/api/runs/nope/replay").status_code == 404
    assert client.get("/api/snapshots/999999").status_code == 404


def test_concurrency_limit_429(client, monkeypatch):
    import api.runs as runs_mod

    runs_mod.MANAGER.max_concurrent = 0
    r = client.post("/api/runs", json={"ticker": "NVDA"})
    assert r.status_code == 429 and "in progress" in r.json()["detail"]


def test_replay_of_a_stored_run(client, api_db):
    rid = api_db["ids"]["nvda"]
    r = client.post(f"/api/runs/{rid}/replay")
    assert r.status_code == 200 and r.json()["replay_of"] == rid
    datas = [d for _, _, d in read_sse(client, r.json()["run_id"])]
    assert datas[0]["type"] == "run_started" and datas[0]["replay_of"] == rid and datas[0]["mock"] is True
    assert datas[-1]["type"] == "run_done" and datas[-1]["replay_of"] == rid
    assert {d["type"] for d in datas} <= set(EVENT_TYPES)
    stored = client.get(f"/api/runs/{rid}").json()
    fc = next(d for d in datas if d["type"] == "forecast")
    prim = next(f for f in stored["forecasts"] if f["is_primary"])
    assert fc["p50"] == prim["p50"] and fc["prob_up"] == prim["prob_up"]
    assert len([d for d in datas if d["type"] == "agent_done"]) == len(stored["reports"])


def test_run_list_tags_and_headline_filter(client, api_db):
    ids = api_db["ids"]
    runs = {r["run_id"]: r for r in client.get("/api/runs").json()["runs"]}
    assert runs[ids["nvda"]]["excluded_from_headline"] == ["mock"]
    assert runs[ids["gold"]]["excluded_from_headline"] == ["legacy"]
    assert runs[ids["head"]]["excluded_from_headline"] == [] and runs[ids["head"]]["outcome"] == "evaluated"
    head = {r["run_id"] for r in client.get("/api/runs?headline_only=true").json()["runs"]}
    assert ids["head"] in head and ids["nvda"] not in head and ids["gold"] not in head
    assert {r["run_id"] for r in client.get("/api/runs?tag=legacy").json()["runs"]} == {ids["gold"]}


def test_run_detail_provenance(client, api_db):
    d = client.get(f"/api/runs/{api_db['ids']['nvda']}").json()
    # price_now and sigma → the price_and_sigma stage snapshot
    sid = d["price"]["snapshot_id"]
    assert sid and d["price"]["price_now"] > 0
    snap = client.get(f"/api/snapshots/{sid}").json()
    assert snap["source_id"] == "yfinance" and snap["url"].endswith("/history") and snap["as_of"]
    assert snap["payload"]["data"]["price_now"] == d["price"]["price_now"]
    assert snap["used_by"]["stages"] == ["price_and_sigma"]
    # forecasts: primary first, every forecast names its plugin, version and resolved params
    fcs = d["forecasts"]
    assert fcs[0]["is_primary"] and fcs[0]["forecaster"] == "monte_carlo_gbm"
    assert {f["forecaster"] for f in fcs[1:]} == {"random_walk", "momentum", "sma_trend", "quant_only"}
    for f in fcs:
        p = f["provenance"]
        assert p["kind"] == "forecaster" and p["plugin"] == f["forecaster"] and p["version"]
        assert p["params"] is not None and p["inputs"]["price_now"]["snapshot_id"] == sid
    assert fcs[0]["provenance"]["inputs"]["s_final"]["value"] == d["scores"]["s_final"]
    # every tool call in a report points to a snapshot whose run is this run
    calls = [tc for r in d["reports"] for tc in r["trace"]]
    assert calls and all(tc["snapshot_id"] for tc in calls if not tc.get("error"))
    s2 = client.get(f"/api/snapshots/{calls[0]['snapshot_id']}").json()
    assert s2["run_id"] == d["run"]["run_id"] and s2["used_by"]["agents"] and s2["payload"]
    # features carry plugin, version, description and unit
    f = next(x for x in d["features"] if x["plugin"] == "rsi")
    assert f["version"] and f["description"] and f["unit"] is not None


def test_legacy_run_detail_says_legacy(client, api_db):
    d = client.get(f"/api/runs/{api_db['ids']['gold']}").json()
    assert d["excluded_from_headline"] == ["legacy"]
    assert d["forecasts"][0]["evaluation"]["actual_price"] == 4000.0
    assert d["forecasts"][0]["evaluation"]["provenance"]["kind"] == "evaluator"


def test_evaluation_headline_excludes_mock_and_legacy(client, api_db):
    r = client.get("/api/evaluation").json()
    rep = r["report"]
    assert rep["n_evaluated_runs"] == 1                       # only the headline run
    assert rep["n_excluded_runs"] >= 1                        # the evaluated legacy run
    assert r["excluded_by_tag"]["mock"] >= 2 and r["excluded_by_tag"]["legacy"] == 1
    assert r["min_n"] == 30
    cell = next(iter(rep["cells"].values()))
    hr = cell["forecasters"]["monte_carlo_gbm"]["hit_rate"]
    assert hr["n"] == 1 and "insufficient" in hr["label"]    # small samples are labelled
    pend = {p["run_id"]: p for p in r["pending"]}
    assert pend[api_db["ids"]["nvda"]]["excluded_from_headline"] == ["mock"]


def test_evaluate_refused_on_fixture_prices(client):
    r = client.post("/api/evaluation/refresh")           # tests run on the fixture transport
    assert r.status_code == 409 and "offline" in r.json()["detail"]


def test_experiments_list_and_diff(client, api_db):
    exps = client.get("/api/experiments").json()["experiments"]
    assert len(exps) >= 2 and all("runs" in e and "excluded" in e for e in exps)
    a, b = exps[0]["id"], exps[1]["id"]
    d = client.get(f"/api/experiments/{a}/diff/{b}").json()
    assert d["changes"] and all({"key", "a", "b"} <= set(c) for c in d["changes"])
    assert client.get(f"/api/experiments/{a}").json()["config"]["provider"] == "mock"


def test_prompts_read_routes(client):
    items = {(p["kind"], p["name"]): p for p in client.get("/api/prompts").json()["prompts"]}
    a = items[("template", "analyst")]
    assert a["versions"][:2] == ["v1", "v2"] and "v2" in a["used_by"] and "valuation" in a["used_by"]["v2"]
    assert items[("template", "bull_reply")]["follows"] == "bull"
    import re

    from core.registry import PLUGINS_DIR

    yaml_text = (PLUGINS_DIR / "agents" / "valuation" / "agent.yaml").read_text(encoding="utf-8")
    focus = re.search(r"^focus:[ \t]*(v\d+)", yaml_text, re.M).group(1)
    assert items[("focus", "valuation")]["active"] == [focus]          # whatever version agent.yaml names
    r = client.get("/api/prompts/template/analyst/v2").json()
    assert r["immutable"] and r["meta"]["id"] == "analyst@v2" and "{role}" in r["body"]
    d = client.get("/api/prompts/template/analyst/diff?a=v1&b=v2").json()
    assert d["changed"] and d["diff"].startswith("--- analyst@v1")
    assert client.get("/api/prompts/template/analyst/v99").status_code == 404
    assert client.get("/api/prompts/template/../etc").status_code in (404, 422)


def test_config_routes(client):
    reg = client.get("/api/registry").json()
    assert any(p["kind"] == "forecaster" and p["id"] == "monte_carlo_gbm" for p in reg["plugins"])
    assert client.get("/api/plugins/forecaster/random_walk").json()["manifest"]["id"] == "random_walk"
    assert {p["id"] for p in client.get("/api/pipelines").json()["pipelines"]} >= {"swing_default", "scalp_default"}
    assert client.get("/api/connectors").json()["read_only"] is True
    ms = {m["id"]: m for m in client.get("/api/models").json()["models"]}
    assert ms["mock"]["est_cost_usd"]["swing"] == 0.0 and ms["gemini-3.5-flash-lite"]["price_in"] == 0.30
    assert "budget_thb" in client.get("/api/budget").json()


def test_ticker_search_and_history(client):
    r = client.get("/api/tickers/search?q=btc").json()
    assert r["results"][0]["symbol"] == "BTC-USD" and r["results"][0]["asset_type"] == "crypto"
    h = client.get("/api/history/NVDA?interval=1d&limit=50").json()
    assert len(h["candles"]) == 50 and h["provenance"]["source_id"] == "yfinance"
    miss = client.get("/api/history/NOSUCHTICKER?interval=1d").json()
    assert miss["candles"] == [] and miss["error"]


# --- read-only guarantee ---------------------------------------------------------------------------------------

def test_fresh_database_reads(client, monkeypatch, tmp_path):
    db = tmp_path / "uncreated" / "sextant.db"
    monkeypatch.setenv("SEXTANT_DB", str(db))
    monkeypatch.setenv("BUDGET_THB", "75")
    assert client.get("/api/runs").json()["runs"] == []
    evaluation = client.get("/api/evaluation").json()
    assert evaluation["pending"] == []
    assert evaluation["report"]["n_evaluated_runs"] == 0
    assert "v2.1" in evaluation["report"]["plan"]
    budget = client.get("/api/budget").json()
    assert budget["budget_thb"] == 75 and budget["tracked_usd"] == 0
    assert budget["by_model"] == [] and budget["runs"] == {}
    models = {m["id"]: m for m in client.get("/api/models").json()["models"]}
    assert models["mock"]["est_cost_usd"]["swing"] == 0
    assert models["gemini-3.5-flash-lite"]["est_cost_usd"]["swing"] > 0
    for method in ("HEAD", "OPTIONS"):
        for route in ("evaluation", "budget", "models"):
            assert client.request(method, f"/api/{route}").status_code < 500
    assert not db.parent.exists()


@pytest.mark.parametrize("content", [b"", b"not a database"])
def test_incompatible_database_is_not_treated_as_absent(client, monkeypatch, tmp_path, content):
    import sqlite3

    db = tmp_path / "incompatible.db"
    db.write_bytes(content)
    monkeypatch.setenv("SEXTANT_DB", str(db))
    for route in ("runs", "evaluation", "budget", "models"):
        with pytest.raises(sqlite3.DatabaseError):
            client.get(f"/api/{route}")
    assert db.read_bytes() == content


def test_ticker_scope_normalizes_asset_aliases(client, api_db):
    runs = client.get("/api/runs", params={"ticker": " btc "}).json()["runs"]
    assert api_db["ids"]["btc"] in {r["run_id"] for r in runs}
    assert {r["ticker"] for r in runs} == {"BTC-USD"}


def test_historical_feature_metadata_does_not_use_a_different_version(client, api_db, fresh_db, monkeypatch):
    import sqlite3

    from core.store import connect

    with sqlite3.connect(api_db["path"]) as source, sqlite3.connect(fresh_db) as copy:
        source.backup(copy)
    run_id = api_db["ids"]["nvda"]
    with connect() as conn:
        conn.execute("UPDATE features SET version = '0.0.0' WHERE run_id = ?", (run_id,))
    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["features"]
    assert all(f["version"] == "0.0.0" and f["description"] is None for f in detail["features"])


def test_evidence_lookup_for_unknown_snapshot_is_not_found(client):
    assert client.get("/api/snapshots/999999").status_code == 404


def _get_urls(client, api_db) -> list[str]:
    from api.main import fastapi_app

    ids = api_db["ids"]
    d = client.get(f"/api/runs/{ids['nvda']}").json()
    exps = [e["id"] for e in client.get("/api/experiments").json()["experiments"]]
    fill = {"run_id": ids["nvda"], "sid": str(d["price"]["snapshot_id"]), "eid": str(exps[0]), "a": str(exps[0]),
            "b": str(exps[-1]), "kind": "template", "name": "analyst", "version": "v2", "pid": "swing_default",
            "ticker": "NVDA", "rid": "1", "category": "fundamentals", "view": "technical"}
    urls = []
    for path, ops in fastapi_app.openapi()["paths"].items():
        if "get" not in ops or not path.startswith("/api/") or path.endswith("/events") or "_test_" in path:
            continue
        if path == "/api/plugins/{kind}/{pid}":
            path = "/api/plugins/forecaster/random_walk"
        for k, v in fill.items():
            path = path.replace("{" + k + "}", v)
        if path.endswith("/diff"):
            path += "?a=v1&b=v2"
        assert "{" not in path, path
        urls.append(path)
    return urls


def test_every_get_route_leaves_the_db_byte_identical(client, api_db):
    """Approved P5 rule: GET routes run in core.store.readonly_scope(); the DB file is unchanged afterwards."""
    urls = _get_urls(client, api_db)
    assert len(urls) >= 20
    before = _sha(api_db["path"])
    for u in urls:
        r = client.get(u)
        assert r.status_code < 500, (u, r.text[:300])
    assert _sha(api_db["path"]) == before


def test_get_routes_cannot_write(client, monkeypatch):
    """A GET handler that tries to write fails (sqlite read-only), proving the scope is in force."""
    import sqlite3

    from api.main import fastapi_app
    from core import experiments

    def _w():
        experiments.get_or_create({"should": "fail"})

    fastapi_app.add_api_route("/api/_test_write", _w, methods=["GET"])
    fastapi_app.router.routes.insert(0, fastapi_app.router.routes.pop())   # before the SPA catch-all (web/dist)

    try:
        with pytest.raises(sqlite3.OperationalError):
            client.get("/api/_test_write")
    finally:
        fastapi_app.router.routes[:] = [r for r in fastapi_app.router.routes if getattr(r, "path", "") != "/api/_test_write"]
