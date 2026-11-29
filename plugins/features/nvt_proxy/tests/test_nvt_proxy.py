from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand_and_recorded(call):
    v = algo.compute(AlgoInputs(payloads={"get_onchain_lite": {"market_cap_usd": 1.2e12, "volume_24h_usd": 4.0e10}}), {})
    assert v.values == {"nvt_proxy": 30.0}
    d = call("get_onchain_lite", coin="BTC-USD")["data"]
    nvt = algo.compute(AlgoInputs(payloads={"get_onchain_lite": d}), {}).values["nvt_proxy"]
    assert nvt == pytest.approx(1 / d["volume_to_mcap"], rel=1e-2)        # the inverse of the tool's ratio
