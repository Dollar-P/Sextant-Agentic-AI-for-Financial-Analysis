"""Features are tested against hand-computed values."""
from pathlib import Path

import pandas as pd

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"period": 4, "near_pct": 0.5}


def bars(closes):
    return pd.DataFrame({"Close": closes}, index=pd.date_range("2026-01-01", periods=len(closes), tz="UTC"))


def test_above_by_hand():
    # SMA4 of [10, 10, 10, 14] = 11 → 14 / 11 - 1 = 27.2727 %
    out = algo.compute(AlgoInputs(bars_by_interval={"1d": bars([10, 10, 10, 14])}), P)
    assert out.values == {"my_value": 27.27, "my_label": "above"}


def test_near_band():
    out = algo.compute(AlgoInputs(bars_by_interval={"1d": bars([10, 10, 10, 10])}), P)
    assert out.values == {"my_value": 0.0, "my_label": "near"}
