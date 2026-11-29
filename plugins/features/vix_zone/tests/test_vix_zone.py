from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"calm": 15, "elevated": 20, "extreme": 30}


@pytest.mark.parametrize("vix,zone", [(12, "calm"), (15, "normal"), (25, "elevated"), (30, "extreme")])
def test_zones(vix, zone):
    v = algo.compute(AlgoInputs(payloads={"get_sentiment": {"vix": vix, "vix_3m_avg": 20}}), P).values
    assert v["vix_zone"] == zone and v["vix_vs_3m_avg_pct"] == pytest.approx((vix / 20 - 1) * 100)
