"""core/config.py: the repo's config drafts validate; ported Funny Oracle behaviour (price lookup, provider rules,
models_for, MODEL_CUTOFFS override); MIGRATION decisions D1, D2, D3, D7, D8, D9 are encoded in config."""
from __future__ import annotations

import copy
import logging
import sys
from datetime import date

import pytest
import yaml

from core import config as C


@pytest.fixture(scope="module")
def cfg():
    return C.load_all(env={})


def test_repo_config_validates(cfg):
    assert set(cfg.pipelines) == {"swing_default", "scalp_default"}
    assert cfg.settings.steps("swing", "1M", "crypto") == 30 and cfg.settings.steps("scalp", "1h", "gold") == 12


# --- ported: price_for / provider_for / models_for -------------------------------------------------------------

def test_price_lookup_exact_prefix_dated_and_fallback(cfg, caplog):
    m = cfg.models
    assert m.price_for("gemini-3.5-flash-lite")["out"] == 2.50
    assert m.price_for("gemini-3.8-flash", date(2026, 12, 31))["in"] == 0.75        # promo until 2026-12-31
    assert m.price_for("gemini-3.8-flash", date(2027, 1, 1))["in"] == 1.50
    assert m.price_for("gemini-3.8-flash-preview-11-2026", date(2027, 1, 1))["in"] == 1.50   # suffixed id
    assert m.price_for("models/gemini-3.5-flash-lite")["in"] == 0.30
    assert m.price_for("local:prism-ml/bonsai-27b") == {"until": None, "in": 0.0, "out": 0.0, "search": 0.0}
    with caplog.at_level(logging.WARNING):
        assert m.price_for("mystery-model") == {"in": 4.00, "out": 20.00, "search": 0.014}
    assert "pessimistic" in caplog.text


def test_provider_for(cfg):
    m = cfg.models
    assert m.provider_for("claude-opus-5-5") == "claude"
    assert m.provider_for("claude-something-new") == "claude"
    assert m.provider_for("local:anything") == "openai_compat"
    assert m.provider_for("gemini-9-ultra") == "gemini" and m.provider_for("models/gemini-3.6-flash") == "gemini"


def test_default_models_only_for_v1_providers(cfg):
    m = cfg.models
    assert m.default_models("gemini", "swing", env={}) == {"analyst": "gemini-3.5-flash-lite",
                                                           "judge": "gemini-3.5-flash-lite"}
    assert m.default_models("openai_compat", "swing", env={"LOCAL_MODEL": "qwen/x"}) == {
        "analyst": "local:qwen/x", "judge": "local:qwen/x"}
    assert m.default_models("openai_compat", "swing", env={})["judge"] == "local:prism-ml/bonsai-27b"
    with pytest.raises(C.ConfigError, match="not allowed for scalp"):
        m.default_models("openai_compat", "scalp", env={})             # local refused for scalp
    with pytest.raises(C.ConfigError, match="no default models"):
        m.default_models("claude", "swing", env={})                    # D9


def test_decisions_encoded(cfg):
    m, s = cfg.models, cfg.settings
    assert m.thinking == {"analyst": "low", "judge": "medium", "debate": "low"}                 # D2
    assert "helper" not in m.model_dump_json()                                                 # D3
    assert m.search.claude_web_search_max_uses == 3
    assert s.evaluation.bootstrap_samples == 1000                                              # D7
    b = s.baselines                                                                            # D1
    assert (b.tilt, b.tilt_unit, b.confidence) == (0.25, "fraction_of_horizon_sigma", 0.6)
    assert b.momentum_lookback == {"swing": 63, "scalp": "horizon_steps"}
    fc = {p: cfg.pipelines[p].stage("forecast").params for p in cfg.pipelines}
    assert fc["swing_default"]["baselines"] == ["random_walk", "momentum", "sma_trend", "quant_only"]
    assert fc["scalp_default"]["baselines"] == ["random_walk", "momentum"]
    assert cfg.pipelines["swing_default"].stage("debate").params["thinking"] == "debate"
    assert s.forecast.lambda_ == 0.5 and s.forecast.mc_paths == 10000 and s.api["max_concurrent_runs"] == 2


# --- ported: MODEL_CUTOFFS override (tests/pro/test_p1_foundation.py::test_model_cutoffs_env_override) -------

def test_model_cutoffs_env_override(caplog):
    env = {"MODEL_CUTOFFS": '{"gemini-3.5-flash-lite": "2026-01-31", "new-model": null}'}
    with caplog.at_level(logging.WARNING):
        m = C.load_models(env=env)
    assert str(m.cutoff_for("gemini-3.5-flash-lite")) == "2026-01-31"
    assert m.cutoff_for("new-model") is None and m.cutoff_for("gemini-3.8-flash") is None
    # D8: every override is logged and kept for the experiment config
    assert "gemini-3.5-flash-lite" in caplog.text and "new-model" in caplog.text
    assert m.cutoff_overrides == {"gemini-3.5-flash-lite": "2026-01-31", "new-model": None}
    assert C.load_models(env={}).cutoff_overrides == {}
    with pytest.raises(C.ConfigError, match="not an ISO date"):
        C.load_models(env={"MODEL_CUTOFFS": '{"x": "Jan 2026"}'})


# --- mcp servers ---------------------------------------------------------------------------------------------

def test_mcp_server_uses_the_running_interpreter(cfg):
    s = next(x for x in cfg.mcp.servers if x.id == "sextant-data")
    assert s.resolved_command() == [sys.executable, "-m", "mcp_server.server"]
    assert s.resolved_cwd() == C.ROOT.resolve()
    assert s.resolved_env({"SEXTANT_DB": "x.db", "GEMINI_API_KEY": "secret"}) == {"SEXTANT_DB": "x.db"}


# --- broken configs give clear errors ---------------------------------------------------------------------------

def _pipe(name="swing_default"):
    return yaml.safe_load((C.PIPELINES_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def _analysts(d):
    return next(s["analysts"] for s in d["stages"] if isinstance(s, dict) and "analysts" in s)


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: _analysts(d)["weights"]["stock"].update(business=0.5), "sum to 1.2500"),
    (lambda d: _analysts(d)["weights"]["gold"].update(oracle=0.0), "not in agents"),
    (lambda d: d["stages"].append("teleport"), "unknown stage type 'teleport'"),
    (lambda d: d["stages"].insert(0, "record"), "appears twice"),
    (lambda d: d["required_stages"].append("news_flash"), "not in stages"),
    (lambda d: d["stages"].insert(0, {"record": {"x": 1}}), "takes no parameters"),
    (lambda d: next(s for s in d["stages"] if isinstance(s, dict) and "judge" in s)["judge"].update(max_adjustment=3),
     "max_adjustment"),
])
def test_bad_pipelines_are_rejected_with_a_reason(mutate, msg):
    d = copy.deepcopy(_pipe())
    mutate(d)
    with pytest.raises(C.ConfigError, match=msg):
        C.parse_pipeline(d, "swing_default.yaml")


def test_scalp_pipeline_rules():
    d = copy.deepcopy(_pipe("scalp_default"))
    d["stages"].insert(4, {"news": {"search": "auto"}})
    with pytest.raises(C.ConfigError, match="no news or debate"):
        C.parse_pipeline(d, "scalp_default.yaml")


def test_stage_plugin_types_are_allowed_when_loaded():
    d = copy.deepcopy(_pipe())
    d["stages"].insert(-1, {"my_stage": {"message": "x"}})
    with pytest.raises(C.ConfigError, match="unknown stage type"):
        C.parse_pipeline(d)
    assert C.parse_pipeline(d, stage_plugins={"my_stage"}).stage("my_stage").params == {"message": "x"}


def test_bad_models_and_settings(tmp_path):
    m = yaml.safe_load((C.CONFIG_DIR / "models.yaml").read_text(encoding="utf-8"))
    m["providers"]["gemini"]["defaults"]["swing"]["judge"] = "claude-opus-5-5"
    (tmp_path / "models.yaml").write_text(yaml.safe_dump(m), encoding="utf-8")
    with pytest.raises(C.ConfigError, match="belongs to claude"):
        C.load_models(tmp_path / "models.yaml", env={})
    s = yaml.safe_load((C.CONFIG_DIR / "settings.yaml").read_text(encoding="utf-8"))
    s["baselines"]["tilt_unit"] = "percent"
    s["horizons"]["swing"]["1W"]["steps"] = 5
    (tmp_path / "settings.yaml").write_text(yaml.safe_dump(s), encoding="utf-8")
    with pytest.raises(C.ConfigError, match="tilt_unit"):
        C.load_settings(tmp_path / "settings.yaml")
