from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_swing_points_by_hand():
    # window 1 → span 3: highs at bars 1 (12) and 5 (15) are local maxima; lows at bars 3 (8) and 7 (9)
    hi = [10, 12, 11, 10, 13, 15, 12, 11, 12]
    lo = [9, 10, 9, 8, 10, 12, 10, 9, 11]
    df = pd.DataFrame({"High": hi, "Low": lo, "Close": [10, 11, 10, 9, 12, 14, 11, 10, 11.5]}, dtype=float)
    v = algo.compute(AlgoInputs(bars_by_interval={"1d": df}), {"window": 1, "lookback": 120, "n": 3}).values
    assert v["resistance"] == [12.0, 15.0] and v["support"] == [9.0, 8.0]
    assert v["pct_to_nearest_resistance"] == pytest.approx((12 / 11.5 - 1) * 100)


def test_falls_back_to_range_extremes():
    df = pd.DataFrame({"High": [1.0, 2, 3, 4], "Low": [0.5, 1.5, 2.5, 3.5], "Close": [1.0, 2, 3, 4]})
    v = algo.support_resistance(df, window=1)
    assert v == {"support": [0.5], "resistance": [4.0]}
