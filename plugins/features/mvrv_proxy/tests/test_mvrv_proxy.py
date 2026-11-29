from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"near_band": 0.05}


def test_by_hand_and_wrong_interval():
    v = algo.compute(AlgoInputs(payloads={"get_indicators": {"interval": "1wk", "last": 120.0, "sma": {"sma200": 100.0}}}), P)
    assert v.values == {"mvrv_proxy_ratio": 1.2, "mvrv_proxy_label": "above"}
    daily = algo.compute(AlgoInputs(payloads={"get_indicators": {"interval": "1d", "last": 1.0, "sma": {"sma200": 1.0}}}), P)
    assert daily.values["mvrv_proxy_label"] == "n/a"           # must be the weekly payload


def test_on_the_recorded_btc_weekly_payload(call):
    d = call("get_indicators", ticker="BTC-USD", interval="1wk")["data"]
    v = algo.compute(AlgoInputs(payloads={"get_indicators": d}), P).values
    assert v["mvrv_proxy_ratio"] == pytest.approx(1 + d["pct_vs_sma"]["sma200"] / 100, abs=2e-3)
