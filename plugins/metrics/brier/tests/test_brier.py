from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_brier_ported():
    p, y = [0.9, 0.2, 0.6], [1, 0, 0]
    assert algo.brier(p, y) == pytest.approx((0.01 + 0.04 + 0.36) / 3)


def test_metric_stores_n_boot():
    rows = [{"prob_up": 0.9, "price_now": 1, "actual_price": 2}, {"prob_up": 0.2, "price_now": 1, "actual_price": 0.5},
            {"prob_up": 0.6, "price_now": 1, "actual_price": 0.5}]
    m = algo.compute(AlgoInputs(forecasts=rows), {"n_boot": 1000, "seed": 2}).metric
    assert m["value"] == pytest.approx(0.41 / 3) and m["n_boot"] == 1000 and m["lo"] <= m["value"] <= m["hi"]
