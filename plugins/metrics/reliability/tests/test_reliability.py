from pathlib import Path

import pytest

from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_reliability_ported():
    rel = algo.reliability([0.05, 0.15, 0.12, 0.95], [0, 1, 0, 1], bins=10)
    assert rel[1] == {"lo": 0.1, "hi": pytest.approx(0.2), "n": 2, "mean_p": pytest.approx(0.135), "freq": 0.5}
    assert rel[-1]["n"] == 1 and rel[-1]["freq"] == 1.0
