"""The P4 finding-2 case: NVDA revenue_growth_yoy 1.032 must reach the model as 103.2 %, so it never converts."""
import json
from pathlib import Path

from core.contracts import AgentReport, AlgoInputs
from core.registry import default_registry, import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_fractions_become_percent_by_hand():
    v = algo.compute(AlgoInputs(payloads={"get_fundamentals": {"revenue_growth_yoy": 1.032, "gross_margin": 0.74921,
                                                               "operating_margin": 0.66082, "roe": None}}), {}).values
    assert v["revenue_growth_yoy_pct"] == 103.2 and v["gross_margin_pct"] == 74.92 and v["operating_margin_pct"] == 66.08
    assert v["roe_pct"] is None and v["profit_margin_pct"] is None


def test_on_the_recorded_nvda_payload(call):
    d = call("get_fundamentals", ticker="NVDA")["data"]
    v = algo.compute(AlgoInputs(payloads={"get_fundamentals": d}), {}).values
    assert v["revenue_growth_yoy_pct"] == round(d["revenue_growth_yoy"] * 100, 2)


def test_a_percent_from_this_feature_is_a_verified_number():
    """The fraction-to-percent case of the smoke run: '103.2' was flagged; with the feature in context it is not."""
    check = default_registry().get("check", "unverified_numbers")
    rep = AgentReport(agent="business", score=0.5, confidence=0.8,
                      key_points=["▲ revenue growth 103.2% YoY", "▲ operating margin 66.08%"], reasoning="r")
    tool = json.dumps({"data": {"revenue_growth_yoy": 1.032, "operating_margin": 0.66082}})
    without = check.module.compute(AlgoInputs(reports=[rep], context={"tool_texts": [tool]}),
                                   check.manifest.default_params())
    assert without.flags == ["unverified_numbers"] and without.values["unverified"] == ["103.2", "66.08"]
    feat = json.dumps(algo.compute(AlgoInputs(payloads={"get_fundamentals": json.loads(tool)["data"]}), {}).values)
    with_feature = check.module.compute(AlgoInputs(reports=[rep], context={"tool_texts": [tool, feat]}),
                                        check.manifest.default_params())
    assert with_feature.flags == []
