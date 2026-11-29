from pathlib import Path

import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")
P = {"fast": 12, "slow": 26, "signal": 9, "recent": 10}


def test_constant_series_has_zero_macd():
    c = pd.Series([50.0] * 60)
    out = algo.compute(AlgoInputs(bars_by_interval={"1d": pd.DataFrame({"Close": c})}), P).values
    assert out["line"] == 0 and out["signal"] == 0 and out["hist"] == 0 and len(out["hist_recent"]) == 10


def test_by_hand_spans_2_3_2():
    # spans 2/3/2 → alphas 2/3, 1/2, 2/3. Closes 1, 4:
    # ema2: 1, 1 + 2/3·3 = 3; ema3: 1, 1 + 1/2·3 = 2.5 → line 0, 0.5; signal 0, 0 + 2/3·0.5 = 1/3
    m = algo.macd(pd.Series([1.0, 4.0]), 2, 3, 2)
    assert list(m["macd"]) == pytest.approx([0, 0.5]) and m["signal"].iloc[-1] == pytest.approx(1 / 3)
    assert m["hist"].iloc[-1] == pytest.approx(0.5 - 1 / 3)
