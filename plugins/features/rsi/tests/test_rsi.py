"""Ported from Funny Oracle tests/test_mcp_tools.py::test_rsi_extremes, plus a hand-computed value."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_rsi_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert algo.rsi(up).iloc[-1] == pytest.approx(100)
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert algo.rsi(down).iloc[-1] == pytest.approx(0)


def test_rsi_by_hand_period_2():
    # closes 1,2,1,2: deltas +1,-1,+1; Wilder ewm(alpha=1/2, adjust=False, min_periods=2)
    c = pd.Series([1.0, 2.0, 1.0, 2.0])
    d = c.diff()
    g = d.clip(lower=0)
    loss = (-d.clip(upper=0))
    # ewm adjust=False from the first valid value: g1=1, g2=0.5*1+0.5*0=0.5, g3=0.5*0.5+0.5*1=0.75
    # l1=0, l2=0.5*0+0.5*1=0.5, l3=0.5*0.5+0.5*0=0.25 → RS=3 → RSI=75
    assert g.iloc[1] == 1 and loss.iloc[2] == 1
    assert algo.rsi(c, 2).iloc[-1] == pytest.approx(75.0)
    out = algo.compute(AlgoInputs(bars_by_interval={"1h": pd.DataFrame({"Close": c})}, context={"interval": "1h"}),
                       {"period": 2})
    assert out.values["rsi"] == pytest.approx(75.0)
