"""get_indicators (layout compute_all_v1) is byte-identical to Funny Oracle indicators.compute_all.

Goldens: tests/fixtures/golden/compute_all.json, made by scripts/golden_from_funny_oracle.py from the old code on
the recorded OHLCV fixtures and the old synthetic series. Also ports the offline compute_all tests of
tests/test_mcp_tools.py (assertions unchanged)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core.registry import default_registry

GOLDEN = json.loads((Path(__file__).parents[4] / "tests" / "fixtures" / "golden" / "compute_all.json")
                    .read_text(encoding="utf-8"))
tool = default_registry().get("source", "get_indicators").module


def _synthetic(n=300, seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame(
        {"Open": close, "High": close * 1.01, "Low": close * 0.99, "Close": close, "Volume": rng.integers(1e5, 1e6, n)},
        index=idx,
    )


@pytest.mark.parametrize("case", sorted(GOLDEN["cases"]))
def test_byte_identical_to_funny_oracle_compute_all(case, fresh_db):
    import core.data as data

    ticker, interval = case.split("|")
    df = _synthetic() if ticker == "synthetic" else data.fetch_ohlcv(ticker, interval)
    new = json.dumps(tool.compute_bundle(df, interval), separators=(",", ":"))
    assert new == GOLDEN["cases"][case]


def test_tool_payload_wraps_the_layout(call):
    import core.data as data

    env = call("get_indicators", ticker="NVDA", interval="1d")
    d = env["data"]
    assert list(d)[:3] == ["ticker", "interval", "last_bar"]
    body = {k: v for k, v in d.items() if k not in ("ticker", "interval", "last_bar")}
    assert json.dumps(body, separators=(",", ":")) == GOLDEN["cases"]["NVDA|1d"]
    assert d["last_bar"] == data.fetch_ohlcv("NVDA", "1d").index[-1].isoformat()


# --- ported offline compute_all tests -----------------------------------------------------------------------

def test_compute_all_synthetic():
    d = tool.compute_bundle(_synthetic())
    assert 0 <= d["rsi14"] <= 100
    assert d["bollinger"]["lower"] < d["bollinger"]["mid"] < d["bollinger"]["upper"]
    assert all(s < d["last"] for s in d["levels"]["support"])
    assert all(r > d["last"] for r in d["levels"]["resistance"])


def test_compute_all_has_signal_labels():
    labels = default_registry().get("feature", "signal_labels").module
    d = tool.compute_bundle(_synthetic())
    sig = d["signals"]
    for k in ("price_vs_bollinger", "rsi_zone", "macd_cross", "macd_momentum", "trend_vs_sma50",
              "trend_vs_sma200", "sma_regime", "volume_state", "volatility_state"):
        assert k in sig, k
    # labels must agree with the raw numbers they summarise
    assert sig["trend_vs_sma50"] == ("above" if d["last"] > d["sma"]["sma50"] else "below")
    assert sig["rsi_zone"] == labels.label_rsi(d["rsi14"])
    assert sig["price_vs_bollinger"] == labels.label_bollinger(d["bollinger"]["pct_b"])
