from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    # TR: bar0 = H−L = 2; bar1 = max(3, |13−10|, |10−10|) = 3; ewm alpha 1/2 → 2, 2.5
    df = pd.DataFrame({"High": [11.0, 13.0], "Low": [9.0, 10.0], "Close": [10.0, 12.5]})
    v = algo.compute(AlgoInputs(bars_by_interval={"1d": df}), {"period": 2, "recent": 100}).values
    assert v["atr14"] == pytest.approx(2.5) and v["atr_pct"] == pytest.approx(20.0)
    assert v["atr_pct_recent"] == pytest.approx([20.0])          # first value is NaN (min_periods = 2)
