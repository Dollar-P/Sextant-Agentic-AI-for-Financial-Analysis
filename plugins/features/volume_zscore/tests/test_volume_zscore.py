import math
from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand_and_no_volume():
    # period 2, volumes 1, 3: mean 2, population sd 1 → z = (3 − 2) / 1 = 1
    out = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Volume": [1.0, 3.0]})}), {"period": 2})
    assert out.values["volume_z20"] == pytest.approx(1.0)
    none = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Volume": [0.0, 0.0]})}), {"period": 2})
    assert none.values["volume_z20"] is None
    flat = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Volume": [5.0, 5.0]})}), {"period": 2})
    assert math.isnan(flat.values["volume_z20"])                # sd 0 → NaN (label n/a), as before
