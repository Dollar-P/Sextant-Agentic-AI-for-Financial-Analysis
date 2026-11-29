import json
from pathlib import Path

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand_and_missing():
    f = {"price": 200.0, "analyst_target_mean": 250.0, "analyst_target_low": 150.0, "analyst_target_high": 300.0,
         "num_analysts": 40}
    v = algo.compute(AlgoInputs(payloads={"get_fundamentals": f}), {}).values
    assert v == {"pct_to_target_mean": 25.0, "pct_to_target_low": -25.0, "pct_to_target_high": 50.0, "n_analysts": 40}
    assert algo.compute(AlgoInputs(payloads={"get_fundamentals": {"price": 10}}), {}).values["pct_to_target_mean"] is None


def test_on_the_recorded_nvda_payload(call):
    d = call("get_fundamentals", ticker="NVDA")["data"]
    v = algo.compute(AlgoInputs(payloads={"get_fundamentals": d}), {}).values
    assert v["pct_to_target_mean"] is None or isinstance(v["pct_to_target_mean"], float)
    json.dumps(v)
