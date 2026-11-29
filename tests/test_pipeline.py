"""End-to-end pipeline with a role-aware fake Gemini (no network, no API) and the mock provider.

Ported from Funny Oracle tests/test_orchestrator.py (assertions unchanged except: Prediction → RunContext, the
scoreboard → the new store) and the two orchestrator tests from tests/test_local_llm.py. The scoreboard evaluation
tests (`test_evaluation_and_metrics`, `test_actual_from_bars`) move to P4 with the evaluator."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import anyio
import numpy as np
import pandas as pd
import pytest

from core import cost, experiments
from core.config import load_pipelines
from core.cost import BudgetExceeded, BudgetGuard
from core.llm import LLM
from core.pipeline import run_pipeline
from core.store import connect
from tests.fakes import FakeExecutor
from tests.role_fake import SCORES, RoleFake, synthetic_prices  # noqa: F401  (fixture)

AGENTS = ["business", "technical", "valuation", "macro", "psychology"]
W = load_pipelines()["swing_default"].stage("analysts").params["weights"]


def run_pred(fake, ticker="NVDA", mode="swing", horizon="1M", **kw):
    llm = LLM("gemini", client=fake)
    return anyio.run(lambda: run_pipeline(f"{mode}_default", ticker, horizon, llm=llm, executor=FakeExecutor(),
                                          seed=7, **kw))


def test_swing_pipeline_end_to_end(fresh_db, synthetic_prices):
    fake = RoleFake()
    p = run_pred(fake)
    assert p.experiment_id is not None and p.search_mode == "grounded"
    assert {r.agent for r in p.reports} == set(AGENTS) and all(r.ok for r in p.reports)
    w = W["stock"]
    expected = sum(w[a] * s * 0.8 for a, s in SCORES.items()) / sum(w[a] * 0.8 for a in SCORES)
    assert p.s_raw == pytest.approx(expected)
    assert p.s_final == pytest.approx(expected + 0.15)
    assert [(d.side, d.turn) for d in p.debate] == [("bull", "opening"), ("bear", "rebuttal"), ("bull", "reply")]
    assert len(p.debate[2].argument.split()) <= 81  # 80 words + ellipsis

    def user_text(contents):
        return " ".join(pt.text or "" for c in contents if c.role == "user" for pt in (c.parts or []))

    by_role = {}
    for _, contents, cfg in fake.requests:
        si = (cfg.system_instruction or "") if cfg else ""
        for key in ("BULL, opening", "BEAR", "BULL giving the final", "JUDGE"):
            if key in si:
                by_role[key] = user_text(contents)
    assert "BULL opening case" not in by_role["BULL, opening"]
    assert "BULL opening case" in by_role["BEAR"]
    assert "BEAR rebuttal case" in by_role["BULL giving the final"]
    assert all(t in by_role["JUDGE"] for t in ("BULL opening case", "BEAR rebuttal case", "BULL reply"))
    assert p.verdict.headline == "Bulls win by a whisker"
    primary = p.forecasts["monte_carlo_gbm"][0]
    assert primary.p10 < primary.p50 < primary.p90
    assert cost.run_cost(p.run_id) > 0
    with connect() as conn:                                   # persisted under one experiment
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (p.run_id,)).fetchone()
        n_rep = conn.execute("SELECT COUNT(*) FROM agent_reports WHERE run_id = ?", (p.run_id,)).fetchone()[0]
        n_use = conn.execute("SELECT COUNT(*) FROM llm_usage WHERE run_id = ?", (p.run_id,)).fetchone()[0]
    assert run["experiment_id"] == p.experiment_id and run["seed"] == 7 and n_rep == 5
    assert n_use >= 5 + 5 + 3 + 1  # 2 turns × 5 analysts (≥), bull, bear, bull reply, judge


def test_failed_agent_is_dropped_and_weights_renormalize(fresh_db, synthetic_prices):
    p = run_pred(RoleFake(fail_agents={"valuation", "business"}, judge_adj=0.0))
    absent = {r.agent for r in p.reports if not r.ok}
    assert absent == {"valuation", "business"}
    w = W["stock"]
    rest = {a: s for a, s in SCORES.items() if a not in absent}
    expected = sum(w[a] * s for a, s in rest.items()) / sum(w[a] for a in rest)
    assert p.s_raw == pytest.approx(expected)


def test_judge_adjustment_is_capped(fresh_db, synthetic_prices):
    p = run_pred(RoleFake(judge_adj=0.9))
    assert p.verdict.adjustment == pytest.approx(0.2)


def test_scalp_skips_debate_and_business_valuation(fresh_db, synthetic_prices):
    p = run_pred(RoleFake(), ticker="BTC-USD", mode="scalp", horizon="15m")
    assert {r.agent for r in p.reports} == {"technical", "macro", "psychology"}
    assert p.debate == [] and p.verdict is not None and p.search_mode == "off"
    assert p.forecasts["monte_carlo_gbm"][0].steps == 15
    assert set(p.forecasts) == {"monte_carlo_gbm", "random_walk", "momentum"}             # D1: scalp baselines


def test_no_search_support_uses_news_researcher(fresh_db, synthetic_prices):
    fake = RoleFake(search_ok=False)
    p = run_pred(fake)
    assert p.search_mode == "news_tool" and p.news.bullets == ["News A"]
    analyst_cfgs = [c for _, _, c in fake.requests if c is not None and "senior" in (c.system_instruction or "")]
    assert analyst_cfgs and not any(t.google_search for c in analyst_cfgs for t in (c.tools or []))


def test_budget_guard_blocks_before_any_call(fresh_db, synthetic_prices):
    fake = RoleFake()
    llm = LLM("gemini", client=fake, guard=BudgetGuard(budget_thb=0.0))
    with pytest.raises(BudgetExceeded):
        anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", llm=llm, executor=FakeExecutor()))
    assert fake.requests == []


def test_invalid_mode_or_horizon():
    with pytest.raises(ValueError):
        anyio.run(lambda: run_pipeline("swing_default", "NVDA", "15m", llm=LLM("gemini", client=RoleFake())))


def test_scalp_sigma_uses_horizon_scale_returns(fresh_db, monkeypatch):
    calls = []

    def fake_fetch(ticker, interval="1d", period=None):
        calls.append((interval, period))
        rng = np.random.default_rng(1)
        n, freq = (1000, "15min") if interval == "15m" else (2000, "1min")
        sig = 0.004 if interval == "15m" else 0.0005
        close = 100 * np.exp(np.cumsum(rng.normal(0, sig, n)))
        idx = pd.date_range(end=datetime.now(timezone.utc), periods=n, freq=freq)
        return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)

    monkeypatch.setattr("core.data.fetch_ohlcv", fake_fetch)
    p = run_pred(RoleFake(), ticker="BTC-USD", mode="scalp", horizon="15m")
    assert ("15m", "60d") in calls
    # σ_horizon ≈ 0.004 spread over 15 one-minute steps
    assert p.forecasts["monte_carlo_gbm"][0].sigma_per_step == pytest.approx(0.004 / 15 ** 0.5, rel=0.1)


def test_scalp_sigma_falls_back_to_per_bar(fresh_db, synthetic_prices):
    p = run_pred(RoleFake(), ticker="BTC-USD", mode="scalp", horizon="15m")  # daily synthetic data only
    assert p.forecasts["monte_carlo_gbm"][0].sigma_per_step == pytest.approx(0.02, rel=0.15)


def test_prediction_records_tracked_and_actual_cost(fresh_db, synthetic_prices):
    p = run_pred(RoleFake())
    with connect() as conn:
        row = conn.execute("SELECT cost_usd, cost_actual_usd FROM runs WHERE run_id = ?", (p.run_id,)).fetchone()
    assert row["cost_actual_usd"] is not None and 0 <= row["cost_actual_usd"] <= row["cost_usd"]


def test_cross_provider_override_rejected(fresh_db, synthetic_prices):
    """Funny Oracle tests/test_events.py::test_cross_provider_override_rejected."""
    with pytest.raises(ValueError, match="one provider per run"):
        run_pred(RoleFake(), models={"analyst": "gemini-3.5-flash-lite", "judge": "claude-haiku-5-5"})


def test_model_override_used_and_stored(fresh_db, synthetic_prices):
    """Funny Oracle tests/test_events.py::test_model_override_used_and_stored (duel ids are not in v1)."""
    fake = RoleFake()
    p = run_pred(fake, models={"analyst": "gemini-3.5-flash-lite", "judge": "gemini-3.8-flash"}, run_id="rid")
    assert p.models == {"analyst": "gemini-3.5-flash-lite", "judge": "gemini-3.8-flash"} and p.run_id == "rid"
    used = {}
    for model, _contents, cfg in fake.requests:
        si = (cfg.system_instruction or "") if cfg else ""
        role = "judge" if ("JUDGE" in si or "BULL" in si or "BEAR" in si) else "analyst"
        if cfg is not None and si:
            used.setdefault(role, set()).add(model)
    assert used == {"analyst": {"gemini-3.5-flash-lite"}, "judge": {"gemini-3.8-flash"}}
    with connect() as conn:
        models = {r[0] for r in conn.execute("SELECT DISTINCT model FROM llm_usage WHERE run_id = 'rid'")}
    assert models == {"gemini-3.5-flash-lite", "gemini-3.8-flash"}


def test_debate_uses_judge_model_with_analyst_thinking(fresh_db, synthetic_prices):
    """MIGRATION D2: bull / bear on the judge model, thinking low; the judge itself medium."""
    fake = RoleFake()
    run_pred(fake, models={"analyst": "gemini-3.5-flash-lite", "judge": "gemini-3.8-flash"})
    levels = {}
    for model, _c, cfg in fake.requests:
        si = (cfg.system_instruction or "") if cfg else ""
        key = "judge" if "JUDGE" in si else "debate" if ("BULL" in si or "BEAR" in si) else None
        if key:
            levels.setdefault(key, set()).add((model, str(cfg.thinking_config.thinking_level)))
    assert levels["debate"] == {("gemini-3.8-flash", "ThinkingLevel.LOW")}
    assert levels["judge"] == {("gemini-3.8-flash", "ThinkingLevel.MEDIUM")}


def test_scalp_refuses_local_models_before_any_call(fresh_db):
    """Funny Oracle tests/test_local_llm.py::test_scalp_refuses_local_models_before_any_call."""
    from tests.test_local_llm import FakeLocal

    fake = FakeLocal([])
    with pytest.raises(ValueError, match="too slow for Scalp"):
        anyio.run(lambda: run_pipeline("scalp_default", "BTC-USD", "15m", llm=LLM("local", client=fake),
                                       executor=FakeExecutor()))
    assert fake.requests == []


def test_local_swing_uses_news_web_mode():
    """Funny Oracle tests/test_local_llm.py::test_local_swing_uses_news_web_mode."""
    from types import SimpleNamespace

    from core.stages import search_mode

    ctx = SimpleNamespace(mode="swing", as_of=None, local=True, llm=None, models={})
    assert anyio.run(lambda: search_mode(ctx)) == "news_web"


def test_default_agent_timeout_is_60():
    """Replaces Funny Oracle tests/test_cost.py::test_agent_timeout_default_is_60 (now in the pipelines)."""
    pipes = load_pipelines()
    assert {p.stage("analysts").params["timeout_s"] for p in pipes.values()} == {60.0}


# --- mock run (P3 "done when") ---------------------------------------------------------------------------------

def _mock(ticker="NVDA", **kw):
    return anyio.run(lambda: run_pipeline("swing_default", ticker, "1M", provider="mock", seed=11, **kw))


def test_mock_run_persists_everything_under_one_experiment(fresh_db):
    ctx = _mock()
    rid = ctx.run_id
    with connect() as conn:
        q = lambda sql: conn.execute(sql, (rid,)).fetchall()  # noqa: E731
        runs = q("SELECT experiment_id, status, seed, models_json FROM runs WHERE run_id = ?")
        snaps = q("SELECT tool, source_id, url, as_of FROM snapshots WHERE run_id = ?")
        feats = q("SELECT DISTINCT plugin FROM features WHERE run_id = ?")
        reps = q("SELECT agent, model, flags_json FROM agent_reports WHERE run_id = ?")
        aggs = q("SELECT stage, s_raw, s_final, detail_json FROM aggregates WHERE run_id = ?")
        fcs = q("SELECT forecaster, is_primary FROM forecasts WHERE run_id = ?")
    assert runs[0]["experiment_id"] == ctx.experiment_id and runs[0]["status"] == "done" and runs[0]["seed"] == 11
    assert snaps and all(s["source_id"] and s["as_of"] for s in snaps)                      # provenance
    assert {"rsi", "macd", "signal_labels"} <= {f["plugin"] for f in feats}
    assert {r["agent"] for r in reps} == set(AGENTS) and {r["model"] for r in reps} == {"mock"}
    assert all(json.loads(r["flags_json"]) == [] for r in reps)                             # mock cites only tool numbers
    assert [a["stage"] for a in aggs] == ["aggregate", "judge"]
    detail = json.loads(aggs[1]["detail_json"])
    assert detail["verdict"]["headline"] and len(detail["debate"]) == 3
    assert {(f["forecaster"], f["is_primary"]) for f in fcs} == {("monte_carlo_gbm", 1), ("random_walk", 0),
                                                                 ("momentum", 0), ("sma_trend", 0), ("quant_only", 0)}
    assert cost.run_cost(rid) == 0.0


def test_same_config_same_experiment_and_seed_reproduces(fresh_db):
    a, b = _mock(), _mock()
    assert a.experiment_id == b.experiment_id
    assert a.forecasts["monte_carlo_gbm"][0] == b.forecasts["monte_carlo_gbm"][0]           # same seed, same output


def test_param_prompt_or_version_change_is_a_new_experiment(fresh_db, tmp_path):
    import shutil

    import core.agents as agents_mod
    from core.registry import default_registry

    base = _mock().experiment_id
    reg = default_registry()
    with pytest.MonkeyPatch.context() as mp:                 # 1) a plugin version bump
        p = reg.get("forecaster", "momentum")
        mp.setattr(p, "manifest", p.manifest.model_copy(update={"version": "1.0.1"}))
        v = _mock().experiment_id
    with pytest.MonkeyPatch.context() as mp:                 # 2) a plugin param (data_quality threshold default)
        dq = reg.get("check", "data_quality")
        schema = json.loads(json.dumps(dq.manifest.params_schema))
        schema["properties"]["tail_bars"]["default"] = 40
        mp.setattr(dq, "manifest", dq.manifest.model_copy(update={"params_schema": schema}))
        pr = _mock().experiment_id
    with pytest.MonkeyPatch.context() as mp:                 # 3) a new prompt version used by one agent
        tmp = tmp_path / "templates"
        shutil.copytree(agents_mod.PROMPTS_DIR, tmp)
        extra = "- One more rule." + chr(10)
        (tmp / "analyst" / "v9.md").write_text((tmp / "analyst" / "v1.md").read_text("utf-8") + extra, encoding="utf-8")
        mp.setattr(agents_mod, "PROMPTS_DIR", tmp)
        ag = reg.get("agent", "technical")
        mp.setattr(ag, "manifest", ag.manifest.model_copy(update={"template": "analyst@v9"}))
        pv = _mock()
        assert pv.prompt_ids["technical"].startswith("analyst@v9") and not pv.errors
    assert len({base, v, pr, pv.experiment_id}) == 4 and _mock().experiment_id == base


@pytest.mark.parametrize("ticker,expected", [
    ("NVDA", {"pct_to_target", "dcf_sanity", "data_age", "real_yield_change", "vix_zone", "score_dispersion"}),
    ("BTC-USD", {"mvrv_proxy", "nvt_proxy", "real_yield_change", "dxy_change", "vix_zone", "score_dispersion"}),
    ("GC=F", {"real_yield_change", "dxy_change", "vix_zone", "score_dispersion"}),
])
def test_injected_features_are_computed_and_recorded(fresh_db, ticker, expected):
    """MIGRATION D4: the numbers the v2 prompts reference are computed in code, recorded with snapshot ids."""
    ctx = _mock(ticker)
    with connect() as conn:
        rows = conn.execute("SELECT plugin, name, value_num, value_text, snapshot_ids_json FROM features"
                            " WHERE run_id = ?", (ctx.run_id,)).fetchall()
    plugins = {r["plugin"] for r in rows}
    assert expected <= plugins, expected - plugins
    sourced = [r for r in rows if r["plugin"] in ("pct_to_target", "mvrv_proxy", "nvt_proxy", "real_yield_change")]
    assert sourced and all(json.loads(r["snapshot_ids_json"]) for r in sourced)       # provenance: snapshot ids
    if ticker == "BTC-USD":
        mv = {r["name"]: (r["value_num"], r["value_text"]) for r in rows if r["plugin"] == "mvrv_proxy"}
        assert mv["mvrv_proxy_ratio"][0] and mv["mvrv_proxy_label"][1] != '"n/a"'       # weekly input resolved
    assert all(r.prompt_id.startswith("analyst@v2") for r in ctx.reports)


# --- analysts and judge are required (review decision) -----------------------------------------------------------

def _nothing_stored(run_id):
    with connect() as conn:
        return all(conn.execute(f"SELECT COUNT(*) FROM {t} WHERE run_id = ?", (run_id,)).fetchone()[0] == 0
                   for t in ("runs", "forecasts", "agent_reports", "aggregates", "features"))


def test_all_analysts_failing_stops_the_run_and_stores_nothing(fresh_db, synthetic_prices):
    from core.stages import RequiredStageFailed

    events = []

    async def on_event(e):
        events.append(e)

    with pytest.raises(RequiredStageFailed, match="no analyst returned a report"):
        run_pred(RoleFake(fail_agents=set(AGENTS)), run_id="noan", on_event=on_event)
    assert _nothing_stored("noan")
    err = events[-1]
    assert err["type"] == "error" and err["fatal"] and "no analyst returned a report" in err["message"]
    assert "forecast" not in [e["type"] for e in events]


def test_failed_judge_stops_the_run_and_stores_nothing(fresh_db, synthetic_prices):
    from core.stages import RequiredStageFailed

    class NoJudge(RoleFake):
        async def _gen(self, model, contents, config):
            if config is not None and "JUDGE" in (config.system_instruction or ""):
                from tests.fakes import text_response

                return text_response("")                       # no usable verdict
            return await super()._gen(model, contents, config)

    with pytest.raises(RequiredStageFailed, match="the judge returned no verdict"):
        run_pred(NoJudge(), run_id="nojudge")
    assert _nothing_stored("nojudge")


def test_pipeline_without_analysts_or_judge_is_refused():
    import copy

    import yaml

    from core.config import PIPELINES_DIR, ConfigError, parse_pipeline

    d = yaml.safe_load((PIPELINES_DIR / "scalp_default.yaml").read_text("utf-8"))
    no_judge = copy.deepcopy(d)
    no_judge["stages"] = [s for s in d["stages"] if not (isinstance(s, dict) and "judge" in s)]
    no_judge["required_stages"] = [s for s in d["required_stages"] if s != "judge"]
    with pytest.raises(ConfigError, match="the judge stage is missing"):
        parse_pipeline(no_judge, "x.yaml")
    not_required = copy.deepcopy(d)
    not_required["required_stages"] = ["resolve_asset"]
    with pytest.raises(ConfigError, match="analysts must be listed in required_stages"):
        parse_pipeline(not_required, "x.yaml")


# --- mock runs are tagged and never count (review decision) ------------------------------------------------------

def test_mock_runs_are_tagged_and_excluded_from_headline_queries(fresh_db, synthetic_prices):
    from core.store import headline_filter

    m = _mock()
    g = run_pred(RoleFake())                                      # a real-provider run (fake client)
    with connect() as conn:
        tags = dict(conn.execute("SELECT run_id, tags_json FROM runs").fetchall())
        kept = {r[0] for r in conn.execute(f"SELECT run_id FROM runs WHERE {headline_filter()}")}
        kept_alias = {r[0] for r in conn.execute(f"SELECT r.run_id FROM runs r WHERE {headline_filter('r')}")}
        conn.execute("UPDATE runs SET cost_usd = 5.0 WHERE run_id = ?", (m.run_id,))   # even if it had a cost
    assert json.loads(tags[m.run_id]) == ["mock"] and json.loads(tags[g.run_id]) == []
    assert kept == kept_alias == {g.run_id}
    assert cost.run_cost(g.run_id) > 0                             # the mock run's 5.0 is ignored by the estimate
    assert BudgetGuard().estimate_usd("swing") == pytest.approx(cost.run_cost(g.run_id) * 1.25)


# --- one experiment per pipeline configuration, whatever the asset (P4 finding 1) --------------------------------

def test_runs_on_different_asset_types_share_one_experiment(fresh_db):
    swing = {t: _mock(t).experiment_id for t in ("NVDA", "BTC-USD", "GC=F")}
    assert len(set(swing.values())) == 1, swing
    scalp = anyio.run(lambda: run_pipeline("scalp_default", "BTC-USD", "15m", provider="mock", seed=1)).experiment_id
    assert scalp != swing["NVDA"]                                   # another pipeline is another experiment


def test_experiment_lists_every_plugin_the_pipeline_can_use(fresh_db):
    ctx = _mock("NVDA")                                            # a stock run still lists the crypto features
    with connect() as conn:
        cfg = json.loads(conn.execute("SELECT config_json FROM experiments WHERE id = ?",
                                      (ctx.experiment_id,)).fetchone()[0])
    ids = {(e["kind"], e["id"]) for e in cfg["plugins"]}
    assert {("feature", "mvrv_proxy"), ("feature", "nvt_proxy"), ("source", "get_onchain_lite"),
            ("feature", "pct_to_target"), ("feature", "score_dispersion"), ("agent", "news_researcher"),
            ("source", "web_search"), ("check", "unverified_numbers"), ("forecaster", "quant_only"),
            ("feature", "signal_labels")} <= ids
    assert ("feature", "graham_number") not in ids                  # disabled plugins are left out
    mc = next(e for e in cfg["plugins"] if e["id"] == "monte_carlo_gbm")
    assert mc["params"]["seed"] is None and mc["params"]["paths"] == 10000   # the per-run seed is not hashed


def test_enabling_a_disabled_plugin_is_a_new_experiment(fresh_db):
    from core.registry import default_registry

    base = _mock().experiment_id
    with pytest.MonkeyPatch.context() as mp:
        g = default_registry().get("feature", "graham_number")
        mp.setattr(g, "manifest", g.manifest.model_copy(update={"enabled": True}))
        on = _mock().experiment_id
    assert on != base and _mock().experiment_id == base


def test_business_and_valuation_get_percent_fields_for_stocks(fresh_db):
    """P4 finding 2: the model reads growth / margins as ready-made percent (fundamentals_pct)."""
    ctx = _mock("NVDA")
    with connect() as conn:
        rows = {r["name"]: r["value_num"] for r in conn.execute(
            "SELECT name, value_num FROM features WHERE run_id = ? AND plugin = 'fundamentals_pct'", (ctx.run_id,))}
    assert rows["revenue_growth_yoy_pct"] == pytest.approx(103.2)
    prompts = {r.agent: r.prompt_id for r in ctx.reports}
    assert prompts["business"] == "analyst@v2+business/focus@v3" and prompts["valuation"] == "analyst@v2+valuation/focus@v4"
