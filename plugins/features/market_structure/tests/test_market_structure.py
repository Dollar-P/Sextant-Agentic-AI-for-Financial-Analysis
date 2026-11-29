import pandas as pd

from core.contracts import AlgoInputs
from core.registry import default_registry


def test_momentum_and_relative_volume():
    p = default_registry().get("feature", "market_structure")
    close = pd.Series(range(100, 130), dtype=float)
    bars = pd.DataFrame({"Close": close, "High": close + 1, "Low": close - 1, "Volume": 10.0})
    outputs = p.module.compute(AlgoInputs(bars_by_interval={"1d": bars}), {}).values
    assert outputs["return_1_pct"] == round(100 / 128, 5)
    assert outputs["relative_volume_20"] == 1
    assert outputs["obv_change_19"] == 190
