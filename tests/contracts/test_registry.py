"""Registry contract tests.

- Every plugin in plugins/ passes the generic contract and nothing is rejected.
- An empty tree loads 0 plugins.
- Every template, copied into a plugin tree, loads.
- Broken plugins are rejected with a clear reason and never loaded.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from core import ROOT, registry
from core.contracts import AlgoOutput

TEMPLATES = ROOT / "templates"
# template folder → (plugins kind dir, manifest file)
TEMPLATE_KINDS = {
    "source": ("sources", "plugin.yaml"), "feature": ("features", "plugin.yaml"),
    "forecaster": ("forecasters", "plugin.yaml"), "aggregator": ("aggregators", "plugin.yaml"),
    "metric": ("metrics", "plugin.yaml"), "check": ("checks", "plugin.yaml"),
    "stage": ("stages", "plugin.yaml"), "agent": ("agents", "agent.yaml"),
}

REAL = registry.load()


# --- the real tree --------------------------------------------------------------------------------------------

def test_real_tree_has_no_rejected_plugins():
    assert REAL.rejected == [], [f"{r.path}: {r.reason}" for r in REAL.rejected]


# Minimum set per kind (review decision): adding a plugin never requires editing this list; removing or
# renaming one of these fails the test.
MINIMUM = {
    "check": {"data_quality"},
    "feature": {"rsi", "macd", "sma", "ema", "bollinger", "atr", "volume_zscore", "support_resistance", "signal_labels"},
    "source": {"get_price_history", "get_indicators", "get_fundamentals", "get_macro", "get_news", "get_sentiment",
               "get_onchain_lite", "web_search", "fetch_url"},
    "forecaster": {"monte_carlo_gbm", "analytic_gbm", "quant_only"},
    "aggregator": {"weighted_mean"},
    "metric": {"hit_rate", "brier", "log_loss", "pinball", "band_coverage", "mape", "reliability", "per_agent_accuracy"},
}


def test_real_tree_has_at_least_the_minimum_plugins():
    got: dict[str, set] = {}
    for p in REAL.all():
        got.setdefault(p.kind, set()).add(p.id)
    for kind, ids in MINIMUM.items():
        missing = ids - got.get(kind, set())
        assert not missing, f"{kind}: missing {sorted(missing)}"


def test_bundle_features_are_loaded():
    src = REAL.get("source", "get_indicators")
    assert src.manifest.bundle.layout == "compute_all_v1"
    assert all(REAL.get("feature", f) for f in src.manifest.bundle.features)


@pytest.mark.parametrize("plugin", REAL.all(), ids=lambda p: f"{p.kind}:{p.id}")
def test_generic_contract(plugin):
    m = plugin.manifest
    assert plugin.path.name == m.id
    assert any((plugin.path / "tests").glob("test_*.py"))
    assert isinstance(m.default_params(), dict)
    if plugin.kind in ("feature", "forecaster", "aggregator", "metric", "check"):
        assert callable(plugin.module.compute)
    if plugin.kind == "check":
        assert m.flags and m.on_fail in ("flag", "retry", "lower_confidence")
    if plugin.kind == "feature":
        assert all(o.description and o.unit for o in m.outputs.values())


def test_empty_tree_loads_zero_plugins(tmp_path):
    reg = registry.load(tmp_path)
    assert reg.count() == 0 and reg.rejected == [] and reg.methods == {}
    assert registry.load(tmp_path / "missing").count() == 0


# --- templates ------------------------------------------------------------------------------------------------

def _install(tmp: Path, template: str) -> Path:
    kind_dir, mf = TEMPLATE_KINDS[template]
    src = TEMPLATES / template
    mid = yaml.safe_load((src / mf).read_text(encoding="utf-8"))["id"]
    dst = tmp / kind_dir / mid
    shutil.copytree(src, dst)
    return dst


def test_agent_template_has_a_focus_file():
    assert (TEMPLATES / "agent" / "focus" / "v1.md").is_file()


@pytest.mark.parametrize("template", sorted(TEMPLATE_KINDS))
def test_each_template_loads_as_a_plugin(tmp_path, template):
    _install(tmp_path, template)
    reg = registry.load(tmp_path)
    assert reg.rejected == [], [r.reason for r in reg.rejected]
    assert reg.count() == 1
    p = reg.all()[0]
    assert p.kind == template and p.enabled is False          # templates ship disabled


def test_method_template_loads(tmp_path):
    (tmp_path / "methods").mkdir()
    shutil.copy(TEMPLATES / "method" / "method.md", tmp_path / "methods" / "my_method.md")
    reg = registry.load(tmp_path)
    assert reg.rejected == [] and reg.methods["my_method"].applies_to_agents == ["valuation"]


def test_all_templates_together(tmp_path):
    for t in TEMPLATE_KINDS:
        _install(tmp_path, t)
    reg = registry.load(tmp_path)
    assert reg.rejected == [] and reg.count() == len(TEMPLATE_KINDS)


# --- broken plugins are rejected with a clear reason -----------------------------------------------------------

def _edit_yaml(path: Path, fn) -> None:
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(d)
    path.write_text(yaml.safe_dump(d, sort_keys=False), encoding="utf-8")


def _set(key, value):
    return lambda d: d.__setitem__(key, value)


BROKEN = [
    # (template, breakage, expected reason fragment)
    ("feature", lambda p: shutil.rmtree(p / "tests"), "no tests"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", _set("version", "1.0")), "version"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", lambda d: d["outputs"]["my_value"].pop("unit")),
     "outputs.my_value.unit"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", lambda d: d["params_schema"]["properties"]["period"].pop("default")),
     "params_schema.period has no default"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", _set("inputs", ["bars"])), "must look like bars:"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", _set("surprise", 1)), "surprise"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", _set("kind", "source")), "kind must be 'feature'"),
    ("feature", lambda p: _edit_yaml(p / "plugin.yaml", _set("id", "other_name")), "must equal the folder name"),
    ("feature", lambda p: (p / "plugin.yaml").write_text("id: [unclosed", encoding="utf-8"), "invalid YAML"),
    ("feature", lambda p: (p / "algo.py").write_text("import not_a_module_xyz\n", encoding="utf-8"),
     "import failed: ModuleNotFoundError"),
    ("feature", lambda p: (p / "algo.py").write_text("compute = 3\n", encoding="utf-8"), "no callable compute()"),
    ("feature", lambda p: (p / "algo.py").write_text("async def compute(i, p):\n    pass\n", encoding="utf-8"),
     "must be a plain def"),
    ("source", lambda p: (p / "tool.py").write_text("def run(params, ctx):\n    pass\n", encoding="utf-8"),
     "must be async def"),
    ("source", lambda p: (p / "tool.py").unlink(), "missing tool.py"),
    ("source", lambda p: _edit_yaml(p / "plugin.yaml", _set("asset_types", ["bonds"])), "asset_types"),
    ("source", lambda p: _edit_yaml(p / "plugin.yaml", _set("input_schema", {"type": "nonsense"})),
     "input_schema is not a valid JSON Schema"),
    ("source", lambda p: _edit_yaml(p / "plugin.yaml", _set("requires_env", ["fred key"])), "UPPER_SNAKE"),
    ("check", lambda p: _edit_yaml(p / "plugin.yaml", _set("on_fail", "explode")), "on_fail"),
    ("metric", lambda p: _edit_yaml(p / "plugin.yaml", lambda d: d.pop("unit")), "unit"),
    ("agent", lambda p: (p / "focus" / "v1.md").write_text("---\nid: x\n---\n## stock\nok\n", encoding="utf-8"),
     "missing or empty sections ['## crypto', '## gold']"),
    ("agent", lambda p: _edit_yaml(p / "agent.yaml", _set("focus", "v2")), "missing focus file focus/v2.md"),
    ("agent", lambda p: _edit_yaml(p / "agent.yaml", _set("tools", {"bonds": []})), "tools keys"),
    ("agent", lambda p: _edit_yaml(p / "agent.yaml", _set("model_role", "helper")), "model_role"),
    ("stage", lambda p: (p / "plugin.yaml").unlink(), "missing plugin.yaml"),
]


@pytest.mark.parametrize("template,breakage,reason", BROKEN, ids=[f"{t}:{r[:30]}" for t, _, r in BROKEN])
def test_broken_plugin_is_rejected_with_a_clear_reason(tmp_path, template, breakage, reason):
    dst = _install(tmp_path, template)
    breakage(dst)
    reg = registry.load(tmp_path)
    assert reg.count() == 0, "a broken plugin must not be loaded"
    assert len(reg.rejected) == 1
    assert reason in reg.rejected[0].reason, reg.rejected[0].reason
    assert reg.rejected[0].path == dst


def test_broken_method_card_is_rejected(tmp_path):
    (tmp_path / "methods").mkdir()
    (tmp_path / "methods" / "bad.md").write_text("no front matter\n", encoding="utf-8")
    reg = registry.load(tmp_path)
    assert reg.methods == {} and "missing YAML front matter" in reg.rejected[0].reason


def test_one_bad_plugin_does_not_block_the_others(tmp_path):
    good = _install(tmp_path, "check")
    bad = tmp_path / "checks" / "broken_check"
    shutil.copytree(good, bad)
    _edit_yaml(bad / "plugin.yaml", _set("id", "broken_check"))
    (bad / "algo.py").write_text("raise RuntimeError('boom at import')\n", encoding="utf-8")
    reg = registry.load(tmp_path)
    assert [p.id for p in reg.all()] == ["my_check"]
    assert reg.rejected[0].id == "broken_check" and "boom at import" in reg.rejected[0].reason
    out = reg.get("check", "my_check").module.compute.__call__  # loaded module is usable
    assert callable(out) and AlgoOutput  # noqa: B018


# --- feature dependencies (feature:<id> inputs) -------------------------------------------------------------------

def test_signal_labels_declares_its_feature_dependencies():
    deps = REAL.get("feature", "signal_labels").manifest.feature_dependencies()
    assert deps == ["rsi", "macd", "sma", "bollinger", "atr", "volume_zscore"]
    assert all(REAL.get("feature", d) for d in deps)


def test_missing_feature_dependency_rejects_the_dependent(tmp_path):
    dst = _install(tmp_path, "feature")
    _edit_yaml(dst / "plugin.yaml", lambda d: d.__setitem__("inputs", ["bars:1d:400", "feature:not_there"]))
    reg = registry.load(tmp_path)
    assert reg.count() == 0
    assert reg.rejected[0].reason == "depends on feature(s) ['not_there'], not loaded"


def test_present_feature_dependency_loads(tmp_path):
    a = _install(tmp_path, "feature")                                   # my_feature
    b = tmp_path / "features" / "uses_it"
    shutil.copytree(a, b)
    _edit_yaml(b / "plugin.yaml", lambda d: d.update(id="uses_it", inputs=["feature:my_feature", "context"]))
    reg = registry.load(tmp_path)
    assert reg.rejected == [] and reg.get("feature", "uses_it").manifest.feature_dependencies() == ["my_feature"]
