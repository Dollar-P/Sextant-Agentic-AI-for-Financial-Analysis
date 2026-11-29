from pathlib import Path

import pytest

from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_by_hand():
    assert algo.mape([110, 95], [100, 100]) == pytest.approx(0.075)
