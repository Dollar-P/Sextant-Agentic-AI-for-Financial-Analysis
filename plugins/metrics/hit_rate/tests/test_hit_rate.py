from pathlib import Path

import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_hit_rate_ported():
    # Funny Oracle tests/pro/test_p5_metrics.py::test_prediction_quality
    assert algo.hit_rate([0.9, 0.2, 0.6, 0.5], [1, 0, 0, 1]) == (2, 3)          # 0.5 is not a call


def test_metric_with_wilson_and_non_overlap():
    rows = [{"ticker": "A", "created_at": 0, "target_time": 10, "prob_up": 0.7, "price_now": 100, "actual_price": 110},
            {"ticker": "A", "created_at": 5, "target_time": 15, "prob_up": 0.7, "price_now": 100, "actual_price": 90},
            {"ticker": "A", "created_at": 10, "target_time": 20, "prob_up": 0.3, "price_now": 100, "actual_price": 90}]
    m = algo.compute(AlgoInputs(forecasts=rows), {"non_overlapping": True}).metric
    assert m["n"] == 2 and m["value"] == 1.0 and m["label"] == "insufficient data"      # row 1 overlaps row 0
    assert m["lo"] == pytest.approx(0.342, abs=1e-3) and m["hi"] == 1.0
    assert algo.compute(AlgoInputs(forecasts=rows), {"non_overlapping": False}).metric["value"] == pytest.approx(2 / 3)
