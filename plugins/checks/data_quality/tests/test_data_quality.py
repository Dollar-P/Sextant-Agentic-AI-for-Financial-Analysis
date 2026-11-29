"""Ported from Funny Oracle tests/pro/test_p1_foundation.py::test_data_quality_flags (assertions unchanged)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from core.contracts import AlgoInputs
from core.registry import import_plugin_file

data_quality = import_plugin_file(Path(__file__).parents[1] / "algo.py")


def _bars(n=60, freq="D", end=None, vol=1000.0):
    end = end or datetime(2026, 11, 20, tzinfo=timezone.utc)
    idx = pd.date_range(end=end, periods=n, freq=freq)
    c = np.linspace(100, 110, n)
    return pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": vol}, index=idx)


def test_data_quality_flags():
    now = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
    assert data_quality.check(_bars(), "swing", "1d", "crypto", now) == []
    assert "stale" in data_quality.check(_bars(end=now - timedelta(days=3)), "swing", "1d", "crypto", now)
    assert "stale" not in data_quality.check(_bars(end=now - timedelta(days=3)), "swing", "1d", "stock", now)
    assert "zero_volume" in data_quality.check(_bars(vol=0.0), "swing", "1d", "stock", now)
    assert "zero_volume" not in data_quality.check(_bars(vol=0.0), "swing", "1d", "gold", now)
    gappy = _bars(60).drop(_bars(60).index[30:45])
    assert "missing_bars" in data_quality.check(gappy, "swing", "1d", "crypto", now)
    assert data_quality.check(None, "swing", "1d", "stock", now) == ["no_data"]
    m = _bars(200, "1min", end=now)
    assert data_quality.check(m, "scalp", "1m", "crypto", now) == []
    assert "stale" in data_quality.check(_bars(200, "1min", end=now - timedelta(minutes=10)), "scalp", "1m",
                                         "crypto", now)


def test_params_defaults_equal_the_old_constants_and_compute_wraps_check():
    import yaml

    from core.contracts import CheckManifest

    m = CheckManifest.model_validate(yaml.safe_load((Path(__file__).parents[1] / "plugin.yaml").read_text("utf-8")))
    assert m.default_params() == data_quality.DEFAULTS
    now = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
    ctx = {"bars": _bars(end=now - timedelta(days=3)), "mode": "swing", "interval": "1d", "asset_type": "crypto",
           "now": now}
    assert data_quality.compute(AlgoInputs(context=ctx), m.default_params()).flags == ["stale"]
    # a param changes the outcome (thresholds are in the experiment hash, not hidden constants)
    looser = {**m.default_params(), "daily_max_age_days": {"stock": 4, "gold": 4, "crypto": 5}}
    assert data_quality.compute(AlgoInputs(context=ctx), looser).flags == []
