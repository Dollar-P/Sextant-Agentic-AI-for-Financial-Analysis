from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    # closes 1,3 with period 2: mid 2, population sd 1 → bands 0 and 4; last close 3 → %B 0.75
    v = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Close": [1.0, 3.0]})}),
                     {"period": 2, "k": 2.0}).values
    assert v == pytest.approx({"upper": 4.0, "mid": 2.0, "lower": 0.0, "pct_b": 0.75})
