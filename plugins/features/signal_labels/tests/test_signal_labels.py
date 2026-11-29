"""Ported from Funny Oracle tests/test_mcp_tools.py label tests (assertions unchanged)."""
from pathlib import Path

import pandas as pd
import pytest

from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


@pytest.mark.parametrize("pct_b,label", [(1.2, "above_upper_band"), (0.9, "near_upper_band"), (0.5, "mid_band"),
                                         (0.1, "near_lower_band"), (-0.3, "below_lower_band"), (None, "n/a")])
def test_label_bollinger(pct_b, label):
    assert algo.label_bollinger(pct_b) == label


@pytest.mark.parametrize("v,label", [(80, "overbought"), (70, "overbought"), (60, "bullish"), (50, "neutral"),
                                     (40, "bearish"), (30, "oversold"), (12, "oversold")])
def test_label_rsi(v, label):
    assert algo.label_rsi(v) == label


def test_label_macd_cross_and_momentum():
    label_macd = algo.label_macd
    assert label_macd(pd.Series([-2, -1, 0.5, 1.0])) == {
        "macd_cross": "bullish_cross", "macd_cross_bars_ago": 1, "macd_momentum": "bullish_strengthening"}
    assert label_macd(pd.Series([2, 1, -0.5]))["macd_cross"] == "bearish_cross"
    old = label_macd(pd.Series([-1, 1, 2, 3, 2.5]))  # cross 3 bars ago is outside the default lookback of 3
    assert old["macd_cross"] == "none" and old["macd_momentum"] == "bullish_fading"
    assert label_macd(pd.Series([-1.0, -2.0]))["macd_momentum"] == "bearish_strengthening"


def test_label_volume_vs_volatility():
    assert [algo.label_volume(z) for z in (2.5, 1.2, 0, -1.5, None)] == ["very_high", "high", "normal", "low", "n/a"]
    assert algo.label_vs(10, 9) == "above" and algo.label_vs(8, 9) == "below" and algo.label_vs(8, None) == "n/a"
    flat = pd.Series([2.0] * 50)
    assert algo.label_volatility(flat) == "normal"
    assert algo.label_volatility(pd.concat([flat, pd.Series([4.0])], ignore_index=True)) == "elevated"
    assert algo.label_volatility(pd.concat([flat, pd.Series([1.0])], ignore_index=True)) == "compressed"


def test_thresholds_are_params():
    assert algo.label_rsi(65, overbought=60) == "overbought"
    assert algo.label_volume(1.5, high=2, very_high=3) == "normal"
