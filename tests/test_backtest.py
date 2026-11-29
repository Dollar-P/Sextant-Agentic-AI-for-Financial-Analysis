"""evaluation/backtest.py — forecast backtester for the no-LLM forecasters.

The lookahead tests are ported from Funny Oracle tests/pro/test_p5_backtest.py: `test_no_lookahead` and
`test_leak_detector_works` keep the oracle design, adapted from trading decisions to forecasts. The speed test
keeps the old target: 3 years × 3 assets × 1,000 random runs in under 60 s.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import pytest

from evaluation import backtest as BT
from evaluation.backtest import BacktestConfig, plugin_forecaster, random_distribution, run_backtest
from tests.synth import synthetic_daily

CFG = BacktestConfig(start="2023-01-02")
TIMINGS: dict[str, float] = {}


def three_assets(seed=0):
    return {"NVDA": ("stock", synthetic_daily("stock", seed=seed, drift=0.0005)),
            "BTC-USD": ("crypto", synthetic_daily("crypto", price=30_000, seed=seed + 1, vol=0.03)),
            "GC=F": ("gold", synthetic_daily("gold", price=1_800, seed=seed + 2, vol=0.01))}


def test_random_walk_is_a_coin_flip_with_calibrated_bands():
    r = run_backtest(plugin_forecaster("random_walk"), three_assets(), CFG)
    s = r.summary(n_boot=200)
    assert s["n"] > 1000 and all(row["prob_up"] == 0.5 for row in r.rows)
    assert s["hit_rate"]["n"] == 0                                  # P(up) = 0.5 is never a call
    assert s["brier"]["value"] == pytest.approx(0.25)
    assert 0.65 < s["band_coverage"]["value"] < 0.95                # σ from the same process → ≈ 80 %
    assert all(r0["created_at"].date().isoformat() >= CFG.start for r0 in r.rows)


def test_momentum_follows_the_trend():
    up = {"UP": ("stock", synthetic_daily("stock", drift=0.003, vol=0.01, seed=4))}
    r = run_backtest(plugin_forecaster("momentum"), up, CFG)
    calls = [row["prob_up"] > 0.5 for row in r.rows]
    assert calls and sum(calls) / len(calls) >= 0.9                # a strong uptrend: (almost) always up
    assert {round(row["prob_up"], 4) for row in r.rows} <= {0.5987, 0.4013, 0.5}   # Φ(±0.25): fixed tilt (D1)


def test_sma_trend_and_quant_only_run_and_are_deterministic():
    data = three_assets(3)
    a = run_backtest(plugin_forecaster("sma_trend"), data, CFG).rows
    b = run_backtest(plugin_forecaster("sma_trend"), data, CFG).rows
    assert a == b and {round(x["prob_up"], 4) for x in a} <= {0.5987, 0.4013, 0.5}
    q = run_backtest(plugin_forecaster("quant_only"), {"NVDA": data["NVDA"]},
                     BacktestConfig(start="2024-06-03")).rows
    assert q and all(0 < x["prob_up"] < 1 for x in q)


def test_random_distribution_is_seeded():
    data = three_assets(5)
    a = random_distribution(data, CFG, n_runs=50, seed=7)
    assert a == random_distribution(data, CFG, n_runs=50, seed=7)
    assert a != random_distribution(data, CFG, n_runs=50, seed=8)
    assert 0.40 < np.mean([d["hit_rate"] for d in a]) < 0.60


# --- lookahead (ported design) ---------------------------------------------------------------------------------

class NextBarOracle:
    """Calls the direction of the *next* close if the view leaks it; otherwise it can only guess from the past."""

    name = "oracle"

    def __init__(self):
        self.calls: list[tuple[int, int, pd.Timestamp, pd.Timestamp]] = []

    def __call__(self, view, ctx):
        c = view.close
        d = int(np.sign(c[-1] - c[-2]))
        self.calls.append((view.i, d, view.df.index[-1], view.ts))
        p = 0.9 if d > 0 else 0.1
        return {"price_now": ctx["price_now"], "p10": 0, "p50": 0, "p90": 0, "prob_up": p,
                "sigma_per_step": ctx["sigma_per_step"], "steps": ctx["steps"], "step_label": "1d"}


class LeakyView(BT.PointInTimeView):
    """A deliberately broken view (one bar too many) — proves the test below can detect a leak."""

    @property
    def close(self):
        return self._close[: self._i + 2]

    @property
    def df(self):
        return self._df.iloc[: self._i + 2]


def _oracle_accuracy(monkeypatch, view_cls):
    df = synthetic_daily("crypto", start="2023-01-01", end="2024-06-30", seed=11)
    monkeypatch.setattr(BT, "PointInTimeView", view_cls)
    o = NextBarOracle()
    run_backtest(o, {"X": ("crypto", df)}, BacktestConfig(horizon_bars={"crypto": 1}, warmup_bars=30))
    close = df["Close"].to_numpy()
    calls = [(i, d) for i, d, _seen, _ts in o.calls if i + 1 < len(close)]
    hits = sum(d == np.sign(close[i + 1] - close[i]) for i, d in calls)
    return hits / len(calls), o.calls


def test_no_lookahead(monkeypatch):
    acc, calls = _oracle_accuracy(monkeypatch, BT.PointInTimeView)
    assert all(seen == ts for _i, _d, seen, ts in calls)       # the last bar a forecaster sees is the decision bar
    assert 0.40 < acc < 0.60                                   # a random walk can't be called from the past


def test_leak_detector_works(monkeypatch):
    acc, _ = _oracle_accuracy(monkeypatch, LeakyView)
    assert acc > 0.95                                          # with one future bar, the oracle is ~perfect


# --- speed (P2 "done when") ------------------------------------------------------------------------------------

def test_baselines_over_three_years_run_under_a_minute(capsys):
    data = three_assets(21)
    assert (data["NVDA"][1].index[-1] - data["NVDA"][1].index[0]).days >= 3 * 365 - 10
    cfg = BacktestConfig(start=None, warmup_bars=30)          # every bar of the 3 years with ≥ 30 bars of history
    t0 = time.perf_counter()
    results = {fid: run_backtest(plugin_forecaster(fid), data, cfg) for fid in
               ("random_walk", "momentum", "sma_trend", "quant_only")}
    summaries = {k: r.summary(n_boot=1000) for k, r in results.items()}
    dist = random_distribution(data, cfg, n_runs=1000)
    elapsed = time.perf_counter() - t0
    assert len(dist) == 1000 and len({d["seed"] for d in dist}) == 1000
    assert np.std([d["brier"] for d in dist]) > 0
    assert all(s["n"] > 2000 for s in summaries.values())
    TIMINGS["baselines_3y_3assets_1000_random"] = elapsed
    with capsys.disabled():
        print(f"\n[backtest timing] 4 baselines + 1000 random runs, 3y x 3 assets: {elapsed:.1f} s "
              f"({summaries['quant_only']['n']} quant_only decisions)")
    assert elapsed < 60, f"took {elapsed:.1f}s"


def test_null_model_lives_in_evaluation_not_core():
    from pathlib import Path

    import evaluation.backtest as bt

    root = Path(bt.__file__).resolve().parents[1]
    assert Path(bt.__file__).parent.name == "evaluation" and callable(bt.random_distribution)
    assert not [p for p in (root / "core").rglob("*.py") if "random_distribution" in p.read_text(encoding="utf-8")]
