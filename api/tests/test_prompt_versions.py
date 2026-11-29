"""Prompt edits create a new version (never overwrite) and, after an explicit confirm, a new experiment.

Runs on a temporary copy of plugins/ and prompts/ so the repo is never changed."""
from __future__ import annotations

import hashlib
import re
import shutil

import anyio
import pytest

ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent.parent


@pytest.fixture()
def sandbox(tmp_path, monkeypatch, client):
    import core.agents as agents_mod
    import core.registry as registry_mod

    plugins, prompts = tmp_path / "plugins", tmp_path / "prompts" / "templates"
    shutil.copytree(ROOT / "plugins", plugins, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    shutil.copytree(ROOT / "prompts" / "templates", prompts)
    monkeypatch.setattr(registry_mod, "PLUGINS_DIR", plugins)
    monkeypatch.setattr(agents_mod, "PROMPTS_DIR", prompts)
    registry_mod.default_registry(reload=True)
    yield {"plugins": plugins, "prompts": prompts}
    monkeypatch.undo()
    registry_mod.default_registry(reload=True)


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _mock_run():
    from core.pipeline import run_pipeline

    return anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", provider="mock", seed=3))


def _next(v: str, k: int = 1) -> str:
    return f"v{int(v[1:]) + k}"


def _agent_version(path) -> str:
    return re.search(r"^version:[ \t]*(\S+)", path.read_text(encoding="utf-8"), re.M).group(1)


def _bumped(v: str) -> str:
    a, b, *_ = (int(x) for x in v.split("."))
    return f"{a}.{b + 1}.0"


def test_prompt_edit_creates_a_new_version_and_a_new_experiment(client, sandbox):
    """Version-agnostic: edits the valuation focus version in use and expects the next free version number."""
    focus = sandbox["plugins"] / "agents" / "valuation" / "focus"
    agent_yaml = sandbox["plugins"] / "agents" / "valuation" / "agent.yaml"
    summary = client.get("/api/prompts/focus/valuation").json()
    base, new_v = summary["active"][0], _next(summary["latest"])
    ver_before = _agent_version(agent_yaml)
    base_before = _sha(focus / f"{base}.md")
    exp_before = _mock_run().experiment_id

    cur = client.get(f"/api/prompts/focus/valuation/{base}").json()
    body = cur["body"].rstrip("\n") + "\nState the main valuation risk in one sentence.\n"
    r = client.post("/api/prompts/focus/valuation", json={"body": body, "notes": "test edit"})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["version"] == new_v and new["meta"]["based_on"] == base and new["used_by"] == []
    assert _sha(focus / f"{base}.md") == base_before                  # the old version is untouched
    # saving alone changes nothing: same config → same experiment
    assert _mock_run().experiment_id == exp_before

    # activation needs an explicit confirm and previews the change first
    plan = client.get(f"/api/prompts/focus/valuation/{new_v}/activation?agents=valuation").json()
    assert plan["new_experiment"] is True
    assert plan["changes"] == [{"agent": "valuation", "file": plan["changes"][0]["file"], "field": "focus",
                                "from": base, "to": new_v, "version_from": ver_before,
                                "version_to": _bumped(ver_before)}]
    url = f"/api/prompts/focus/valuation/{new_v}/activate"
    assert client.post(url, json={"agents": ["valuation"]}).status_code == 409
    r = client.post(url, json={"agents": ["valuation"], "confirm": True})
    assert r.status_code == 200 and r.json()["applied"] is True
    yaml_text = agent_yaml.read_text(encoding="utf-8")
    assert f"focus: {new_v}" in yaml_text and f"version: {_bumped(ver_before)}" in yaml_text
    assert "# Funny Oracle agents/valuation.py" in yaml_text                   # comments are kept

    ctx = _mock_run()
    assert ctx.experiment_id != exp_before                            # a new experiment
    rep = next(r for r in ctx.reports if r.agent == "valuation")
    assert rep.prompt_id.endswith(f"valuation/focus@{new_v}") and rep.agent_version == _bumped(ver_before)
    assert client.get("/api/prompts/focus/valuation").json()["active"] == [new_v]


def test_versions_are_never_overwritten_and_bad_edits_are_refused(client, sandbox):
    t = sandbox["prompts"] / "analyst"
    before = {p.name: _sha(p) for p in t.glob("v*.md")}
    latest = client.get("/api/prompts/template/analyst").json()["latest"]
    body = client.get(f"/api/prompts/template/analyst/{latest}").json()["body"]
    assert client.post("/api/prompts/template/analyst", json={"body": body}).status_code == 422          # no change
    assert client.post("/api/prompts/template/analyst",
                       json={"body": body + "\nUse {made_up_var}.\n"}).status_code == 422              # unknown var
    a = client.post("/api/prompts/template/analyst", json={"body": body + "\nBe brief.\n"}).json()
    b = client.post("/api/prompts/template/analyst", json={"body": body + "\nBe very brief.\n"}).json()
    assert (a["version"], b["version"]) == (_next(latest), _next(latest, 2))
    assert {p.name: _sha(p) for p in t.glob("v*.md") if p.name in before} == before
    assert a["meta"]["variables"] == sorted(a["meta"]["variables"]) and "role" in a["meta"]["variables"]
    focus_body = client.get("/api/prompts/focus/macro/v2").json()["body"]
    assert client.post("/api/prompts/focus/macro", json={"body": focus_body.split("## crypto")[0]}).status_code == 422
    # bull_reply follows bull's template version: cannot be activated on its own
    nb = client.get("/api/prompts/template/bull_reply/v2").json()["body"] + "\nShort.\n"
    v = client.post("/api/prompts/template/bull_reply", json={"body": nb}).json()["version"]
    r = client.get(f"/api/prompts/template/bull_reply/{v}/activation?agents=bull")
    assert r.status_code == 422 and "follows the bull template" in r.json()["detail"]
    # wrong agent / unknown agent / focus of another agent
    assert client.get(f"/api/prompts/template/analyst/{a['version']}/activation?agents=judge").status_code == 422
    assert client.get(f"/api/prompts/template/analyst/{a['version']}/activation?agents=nobody").status_code == 422
    assert client.get("/api/prompts/focus/macro/v2/activation?agents=technical").status_code == 422


def test_failed_activation_rolls_back(client, sandbox, monkeypatch):
    import api.prompts as P

    yaml_path = sandbox["plugins"] / "agents" / "macro" / "agent.yaml"
    before = _sha(yaml_path)
    body = client.get("/api/prompts/focus/macro/v2").json()["body"] + "\nNote.\n"
    v = client.post("/api/prompts/focus/macro", json={"body": body}).json()["version"]
    monkeypatch.setattr(P, "_bump", lambda v: "not-a-version")              # makes the manifest invalid
    r = client.post(f"/api/prompts/focus/macro/{v}/activate", json={"agents": ["macro"], "confirm": True})
    assert r.status_code == 422 and "no longer loads" in r.json()["detail"]
    assert _sha(yaml_path) == before
