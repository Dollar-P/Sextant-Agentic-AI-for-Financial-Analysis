from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    # span 12 → alpha 2/13; closes 10, 23 → 10 + 2/13·13 = 12
    v = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Close": [10.0, 23.0]})}), {}).values
    assert v["ema12"] == pytest.approx(12.0) and v["ema26"] == pytest.approx(10 + 2 / 27 * 13)
