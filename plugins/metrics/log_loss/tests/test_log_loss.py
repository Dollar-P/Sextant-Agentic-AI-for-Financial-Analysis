import math
from pathlib import Path

import pytest

from core.registry import import_plugin_file

algo = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def test_log_loss_ported():
    p, y = [0.9, 0.2, 0.6], [1, 0, 0]
    assert algo.log_loss(p, y) == pytest.approx(-(math.log(0.9) + math.log(0.8) + math.log(0.4)) / 3)
