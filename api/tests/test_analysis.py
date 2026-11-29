from __future__ import annotations

import asyncio
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from api import analysis_jobs as jobs, runs
from api.analysis import Analysis
from api.main import ReadOnlyGets, create_app
from api.tests.conftest import read_sse
from api.tests.fake_analysis import DisplayBackend, fake_llm
from core import cost, store
from core.execution_lock import ExecutionBusy, execution_owner
from core.llm.gateway import AgentResult, ExecutionStopped, LLM

BASE = "http://127.0.0.1:8000"
HEADERS = {"Origin": BASE}
SELECTION = {"ticker": "nvda", "mode": "swing", "horizon": "1W", "profile_id": "local-swing"}


def client_for(service):
    return TestClient(ReadOnlyGets(create_app(service)), base_url=BASE, client=("127.0.0.1", 51234))


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "fresh.db"
    monkeypatch.setenv("SEXTANT_DB", str(path))
    monkeypatch.setenv("SEXTANT_ANALYSIS_ENABLE", "1")
    monkeypatch.setenv("SEXTANT_ANALYSIS_GEMINI_SOFT_STOP", "1")
    monkeypatch.setenv("LOCAL_BASE_URL", "http://localhost:1234/v1")
    monkeypatch.setenv("LOCAL_MODEL", "fixture-local")
    monkeypatch.setenv("BUDGET_THB", "100")
    monkeypatch.setenv("USD_THB", "33")
    monkeypatch.setattr(runs, "MANAGER", runs.RunManager())
    return path


def preview(client, **overrides):
    response = client.post("/api/analysis/preview", headers=HEADERS, json={**SELECTION, **overrides})
    assert response.status_code == 200, response.json()
    return response.json()


def confirm(client, quoted, key=None, **other):
    body = {"preview_id": quoted["preview_id"], "confirmed": True, "request_id": key or uuid.uuid4().hex, **other}
    return client.post("/api/analysis/jobs", headers=HEADERS, json=body)


def test_disabled_and_request_origin_leave_fresh_database_absent(setup):
    with client_for(Analysis(local_launcher=True)) as client:  # transport is fixture, and no test adapter was injected
        assert client.get("/api/analysis/jobs?ticker=NVDA").json() == {"jobs": []}
        assert client.get("/api/analysis/options").json()["profiles"][1]["disabled_reason"]
        assert client.post("/api/analysis/preview", headers=HEADERS, json=SELECTION).status_code == 403
        assert client.post("/api/analysis/preview", headers={"Origin": "http://example.test"}, json=SELECTION).status_code == 403
        assert client.post("/api/analysis/preview", headers={"Origin": BASE, "Host": "example.test"}, json=SELECTION).status_code == 403
        assert client.post("/api/analysis/preview", headers={**HEADERS, "X-Forwarded-Host": "127.0.0.1"}, json=SELECTION).status_code == 403
        assert not setup.exists()


def test_configuration_choices_and_preview_binding(setup, monkeypatch):
    calls = []
    with client_for(Analysis(local_launcher=True, fake_llm=lambda *a, **kw: calls.append(a))) as client:
        config = client.get("/api/analysis/options").json()
        assert config["default_profile"] == "mock"
        local = next(p for p in config["profiles"] if p["id"] == "local-swing")
        assert all(p["mode"] == "swing" for p in local["pipelines"])
        assert local["pipelines"][0]["models"]["analyst"] == "local:fixture-local"
        before = setup.read_bytes()
        quoted = preview(client)
        assert quoted["estimated_usd"] == 0 and quoted["ticker"] == "NVDA"
        gemini_quote = preview(client, profile_id="gemini-swing")
        assert sum(gemini_quote["cost_components"].values()) == pytest.approx(gemini_quote["estimated_usd"])
        assert gemini_quote["cost_components"]["base_usd"] == 0.20
        assert gemini_quote["observed_cost"] == {"sample_count": 0, "median_tracked_usd": None}
        assert setup.read_bytes() == before
        assert confirm(client, quoted, confirmed=False).status_code == 422
        assert client.post("/api/analysis/preview", headers=HEADERS, json={**SELECTION, "model": "anything"}).status_code == 422
        assert client.post("/api/analysis/preview", headers=HEADERS,
                           json={**SELECTION, "mode": "scalp", "horizon": "15m"}).status_code == 422
        monkeypatch.setenv("LOCAL_MODEL", "changed")
        assert confirm(client, quoted).json()["detail"]["code"] == "preview_changed"
        monkeypatch.setenv("SEXTANT_ANALYSIS_GEMINI_SOFT_STOP", "0")
        assert client.post("/api/analysis/preview", headers=HEADERS,
                           json={**SELECTION, "profile_id": "gemini-swing"}).status_code == 403
        assert not calls


def test_usage_telemetry_upgrade_preserves_old_rows(setup):
    from api.queries import telemetry_summary, usage_rows

    with sqlite3.connect(setup) as conn:
        conn.executescript(store.SCHEMA.replace(", telemetry_json TEXT", ""))
        conn.execute("INSERT INTO llm_usage (run_id, created_at, agent) VALUES ('previous', '2026-11-28', 'judge')")
    before = setup.read_bytes()
    prior = usage_rows("previous")
    assert prior[0]["latency_ms"] is None and telemetry_summary(prior) is None
    assert setup.read_bytes() == before
    cost.record(cost.Usage("local:fixture-local", input_tokens=42, cached_input_tokens=12), "judge", "future",
                latency_ms=15, telemetry={"operation": "repair"})
    new = telemetry_summary(usage_rows("future"))
    assert new["repairs"] == 1 and new["request_ms"] == 15 and new["cached_input_tokens"] == 12
    assert usage_rows("previous") == prior


def test_exact_duplicates_busy_and_cancellation_after_in_flight_call(setup):
    entered, release = threading.Event(), threading.Event()
    calls = []

    class Blocking(DisplayBackend):
        async def run(self, **kwargs):
            self.llm.before_call()
            calls.append(kwargs["agent"])
            entered.set()
            await asyncio.to_thread(release.wait, 15)
            self.llm._account(cost.Usage(kwargs["model"], 20, 10), kwargs["agent"])
            return AgentResult(output=super()._answer(kwargs["schema"], kwargs["agent"], "NVDA", [], ""))

    def build(provider, **kwargs):
        llm = LLM(provider, **kwargs)
        llm.backend = Blocking(llm)
        return llm

    with client_for(Analysis(local_launcher=True, fake_llm=build)) as client:
        quote, different = preview(client), preview(client, horizon="1M")
        token = uuid.uuid4().hex
        try:
            with ThreadPoolExecutor() as pool:
                first, duplicate = pool.submit(confirm, client, quote, token), pool.submit(confirm, client, quote, token)
                r1, r2 = first.result(10), duplicate.result(10)
            assert r1.status_code == r2.status_code == 202
            rid = r1.json()["run_id"]
            assert rid == r2.json()["run_id"] and entered.wait(10)
            assert confirm(client, quote).json()["detail"]["code"] == "preview_used"
            assert confirm(client, different, token).json()["detail"]["code"] == "idempotency_conflict"
            assert confirm(client, different).json()["detail"]["code"] == "busy"
            stop = client.post(f"/api/analysis/jobs/{rid}/cancel", headers=HEADERS).json()
            assert stop["state"] == "running" and stop["cancel_requested_at"]
        finally:
            release.set()
        read_sse(client, rid)
        status = client.get(f"/api/analysis/jobs/{rid}").json()
        assert status["state"] == "cancelled" and status["recorded_calls"] == len(calls) == 1
        assert status["report_url"] is None
        assert client.post(f"/api/analysis/jobs/{rid}/cancel", headers=HEADERS).json()["state"] == "cancelled"
    with client_for(Analysis(local_launcher=True, fake_llm=build)) as client:
        assert confirm(client, quote, token).json()["run_id"] == rid
        assert len(calls) == 1


def test_budget_rejection_and_call_boundary_stop(setup, monkeypatch):
    charged = []

    class Expensive(DisplayBackend):
        async def probe(self, model, feature):
            self.llm.before_call()
            charged.append(feature)
            self.llm._account(cost.Usage(model, output_tokens=300_000), "probe")
            self.llm.after_call(True)
            return False, False

    def expensive(provider, **kwargs):
        llm = LLM(provider, **kwargs)
        llm.backend = Expensive(llm)
        return llm

    with client_for(Analysis(local_launcher=True, fake_llm=expensive)) as client:
        monkeypatch.setenv("BUDGET_THB", "1")
        quote = preview(client, profile_id="gemini-swing")
        assert not quote["budget_ok"]
        assert confirm(client, quote).json()["detail"]["code"] == "budget_exceeded" and not charged
        monkeypatch.setenv("BUDGET_THB", "100")
        quote = preview(client, profile_id="gemini-swing")
        # Probes may be in the shared capability cache from another test; this database starts empty.
        assert quote["budget_ok"] and quote["call_scope"]["possible_probes"] == 2
        rid = confirm(client, quote).json()["run_id"]
        read_sse(client, rid)
        job = jobs.get(rid)
        assert job["error_code"] == "budget_exceeded"
        assert len(charged) == job["recorded_calls"] == 1
        assert job["tracked_usd"] >= quote["stop_usd"] and job["report_url"] is None


def test_saved_partial_and_restart_reconciliation_with_backup(setup):
    with store.connect() as conn:
        conn.execute("INSERT INTO cache VALUES ('before', '{}', 0)")
    with client_for(Analysis(local_launcher=True, fake_llm=fake_llm)) as client:
        backups = list(setup.parent.glob("*.before-analysis-v1-*.bak"))
        assert len(backups) == 1
        with sqlite3.connect(backups[0]) as backup:
            assert backup.execute("SELECT key FROM cache").fetchone()[0] == "before"
            assert backup.execute("SELECT 1 FROM sqlite_master WHERE name='analysis_jobs'").fetchone() is None
        with pytest.raises(ExecutionBusy), execution_owner():
            pytest.fail("another process cannot own execution")
        quote = preview(client, think_preset="deep", purpose="smoke")
        rid = confirm(client, quote).json()["run_id"]
        events = read_sse(client, rid)
        assert any(e[0] == "agent_failed" for e in events)
        assert any(e[0] == "run_done" for e in events)
        saved = client.get(f"/api/runs/{rid}").json()
        assert saved["run"]["source"] == "api-managed" and "smoke" in saved["run"]["tags"]
        assert saved["job"]["state"] == "partial" and len(saved["forecasts"]) == 5
        last = events[2][1]
        assert read_sse(client, rid, headers={"Last-Event-ID": str(last)}) == events[3:]
    with store.connect() as conn:
        row = conn.execute("SELECT launch_json FROM analysis_jobs WHERE run_id=?", (rid,)).fetchone()
        conn.execute("UPDATE analysis_jobs SET state='running' WHERE run_id=?", (rid,))
    # Startup first reconciles the already committed research, then releases the active slot.
    with client_for(Analysis(local_launcher=True, fake_llm=fake_llm)) as client:
        assert jobs.get(rid)["state"] == "partial"
    abandoned = uuid.uuid4().hex
    request_id, preview_id = uuid.uuid4().hex, uuid.uuid4().hex
    with store.connect() as conn:
        conn.execute("INSERT INTO analysis_jobs (run_id, request_id, preview_id, fingerprint, ticker, launch_json, "
                     "state, created_at, updated_at, stage, call_in_flight) VALUES (?,?,?,?,?,?,'running',?,?,?,1)",
                     (abandoned, request_id, preview_id, "finger", "NVDA", row[0], jobs.now(), jobs.now(), "analysts"))
    with client_for(Analysis(local_launcher=True, fake_llm=lambda *_a, **_kw: pytest.fail("startup resumed execution"))) as client:
        job = client.get(f"/api/analysis/jobs/{abandoned}").json()
        assert job["state"] == "interrupted" and job["billing_uncertain"] and not job["events_available"]
        assert client.get(f"/api/runs/{abandoned}").json()["job"]["state"] == "interrupted"
        assert confirm(client, {"preview_id": preview_id}, request_id).json()["run_id"] == abandoned
        assert len(list(setup.parent.glob("*.before-analysis-v1-*.bak"))) == 1
        assert client.get("/api/analysis/jobs?ticker=NVDA").json()["jobs"][0]["run_id"] == abandoned


def test_managed_gemini_physical_calls_are_guarded_and_ambiguous_failure_is_not_retried(setup):
    # Uses the real adapter, with an injected SDK client and no network.
    from google.genai import types

    entered = []
    checkpoints = []
    accounted = []

    async def generate_content(**kw):
        entered.append(kw)
        if len(entered) > 1:
            raise TimeoutError("fake transport failed")
        return types.GenerateContentResponse(usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=12))

    model = preview_model()
    sdk = NS(aio=NS(models=NS(generate_content=generate_content)))
    llm = LLM("gemini", client=sdk, run_id="adapter", before_call=lambda: checkpoints.append(True),
              after_call=accounted.append)

    async def exercise():
        await llm.backend.probe(model, "search")
        with pytest.raises(ExecutionStopped, match="billing_uncertain"):
            await llm.backend._generate(model, "fake repair", types.GenerateContentConfig(), "judge")

    asyncio.run(exercise())
    assert len(entered) == len(checkpoints) == 2 and accounted == [True, False]
    assert cost.run_cost("adapter") > 0
    from api.queries import telemetry_summary, usage_rows

    rows = usage_rows("adapter")
    assert len(rows) == 1 and rows[0]["latency_ms"] >= 0
    telemetry = telemetry_summary(rows)
    assert telemetry["probes"] == telemetry["search_enabled_requests"] == 1
    assert telemetry["reported_search_queries"] == telemetry["returned_sources"] == telemetry["repairs"] == 0
    assert telemetry["cached_input_tokens"] is None


def preview_model():
    from core.pipeline import resolve_models

    return resolve_models("gemini", "swing")["analyst"]
