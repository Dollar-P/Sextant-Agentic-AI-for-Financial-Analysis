from pathlib import Path

import pytest

from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_band_coverage_ported():
    assert algo.band_coverage([1, 1, 1], [3, 3, 3], [2, 4, 3]) == pytest.approx(2 / 3)
