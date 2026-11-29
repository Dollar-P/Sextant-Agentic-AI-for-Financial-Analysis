from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand_and_short_history():
    c = pd.Series(np.arange(1, 61, dtype=float))          # 1..60
    v = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Close": c})}), {}).values
    assert v["sma20"] == pytest.approx(50.5) and v["sma50"] == pytest.approx(35.5)   # mean(41..60), mean(11..60)
    assert v["pct_vs_sma20"] == pytest.approx((60 / 50.5 - 1) * 100)
    assert v["sma200"] is None and v["pct_vs_sma200"] is None
