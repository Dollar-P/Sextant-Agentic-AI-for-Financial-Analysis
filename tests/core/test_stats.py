"""core/stats.py. Ported from Funny Oracle tests/pro/test_p5_metrics.py (statistics tests) and
tests/test_montecarlo.py (σ tests); assertions unchanged, imports adapted."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from core import stats as S
from core.stats import horizon_returns, sigma_horizon_per_step, sigma_per_bar


def _sharpe(r, ppy: float = 365) -> float:
    """Copy of Funny Oracle evaluation/metrics.py::sharpe (a trading metric, not ported) used by one stats test."""
    r = np.asarray(r, dtype=float)
    if len(r) < 2:
        return 0.0
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(ppy)) if sd > 1e-12 else 0.0


# --- test_p5_metrics.py ---------------------------------------------------------------------------------------

def test_wilson_ci_textbook():
    lo, hi = S.wilson_ci(8, 10)
    assert (round(lo, 3), round(hi, 3)) == (0.490, 0.943)
    lo, hi = S.wilson_ci(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-4)
    assert S.wilson_ci(0, 0) == (0.0, 1.0)


def test_block_bootstrap_coverage_on_iid_data():
    covered = 0
    for seed in range(60):
        x = np.random.default_rng(seed).normal(0.0, 1.0, 200)
        _, lo, hi = S.block_bootstrap(x, np.mean, n_boot=400, seed=seed)
        covered += lo <= 0.0 <= hi
    assert covered / 60 >= 0.88


def test_block_bootstrap_is_seeded_and_block_length():
    x = np.random.default_rng(1).normal(0, 1, 125)
    assert S.block_bootstrap(x, np.mean, n_boot=200, seed=5) == S.block_bootstrap(x, np.mean, n_boot=200, seed=5)
    assert S.default_block(125) == 5 and S.default_block(1000) == 10


def test_bootstrap_diff_paired():
    x = np.random.default_rng(2).normal(0.001, 0.01, 300)
    est, lo, hi = S.bootstrap_diff(x, x, lambda a: _sharpe(a, 1), n_boot=300)
    assert est == 0.0 and lo == 0.0 and hi == 0.0                     # identical series → exactly zero
    est, lo, hi = S.bootstrap_diff(x + 0.01, x, np.mean, n_boot=300)
    assert est == pytest.approx(0.01) and lo == pytest.approx(0.01) and hi == pytest.approx(0.01)


def test_non_overlapping_and_effective_n():
    rows = [(0, "A", 0, 30), (1, "A", 10, 40), (2, "A", 30, 60), (3, "B", 5, 35), (4, "A", 59, 90), (5, "A", 60, 90)]
    assert S.non_overlapping(rows) == [0, 3, 2, 5]
    assert S.effective_n(100, 1.0) == 50


def test_percentile_rank_and_metric_labels():
    assert S.percentile_rank(5, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]) == pytest.approx(0.45)
    m = S.metric(0.55, n=29, lo=0.4, hi=0.7).to_dict()
    assert m["label"] == "insufficient data" and m["sufficient"] is False and m["n"] == 29
    assert S.metric(0.55, n=30).to_dict()["label"] == "ok"
    assert S.metric(float("inf"), n=40).to_dict()["value"] is None
    assert "Bonferroni" in S.multiple_comparisons_note(10)


# --- test_montecarlo.py (σ helpers, now in core/stats.py) -----------------------------------------------------

def test_sigma_per_bar():
    rng = np.random.default_rng(0)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.015, 2000))))
    assert sigma_per_bar(close) == pytest.approx(0.015, rel=0.05)
    with pytest.raises(ValueError):
        sigma_per_bar(pd.Series([1.0, 2.0]))


def _bars(n, freq_min, sigma_bar, seed=0, start="2026-09-01"):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq=f"{freq_min}min", tz="UTC")
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, sigma_bar, n))), index=idx)


def test_horizon_returns_span_exactly_the_horizon():
    c = _bars(100, 15, 0.002)
    r = horizon_returns(c, 15)
    assert len(r) == 99
    assert r.iloc[0] == pytest.approx(math.log(c.iloc[1] / c.iloc[0]))
    r4h = horizon_returns(_bars(100, 60, 0.004), 240)
    assert len(r4h) == 96


def test_horizon_returns_skip_gaps():
    c = _bars(40, 15, 0.002)
    gapped = pd.concat([c.iloc[:20], c.iloc[20:].shift(1, freq="16h")])  # overnight gap
    r = horizon_returns(gapped, 15)
    assert len(r) == 38  # the return across the gap is excluded


def test_sigma_horizon_per_step_matches_random_walk():
    # 1h horizon on 1h bars with σ_bar 0.004 → σ_h ≈ 0.004; 12 sim steps → per step 0.004/√12
    c = _bars(3000, 60, 0.004, seed=3)
    s = sigma_horizon_per_step(c, 60, 12)
    assert s == pytest.approx(0.004 / math.sqrt(12), rel=0.05)
    # 4h horizon from 1h bars: σ_h ≈ 0.004·√4
    s4 = sigma_horizon_per_step(c, 240, 16)
    assert s4 == pytest.approx(0.004 * 2 / 4, rel=0.08)


def test_sigma_horizon_captures_fat_horizon_moves_better_than_per_bar():
    # trending/clustered horizon moves: per-bar σ × √steps underestimates when bars autocorrelate
    rng = np.random.default_rng(5)
    n = 2000
    shocks = np.repeat(rng.normal(0, 0.003, n // 4), 4)  # 4 identical 15m moves per hour → momentum
    idx = pd.date_range("2026-09-01", periods=n, freq="15min", tz="UTC")
    c = pd.Series(100 * np.exp(np.cumsum(shocks)), index=idx)
    per_bar = sigma_per_bar(c)
    s = sigma_horizon_per_step(c, 60, 4)
    assert s > per_bar * 1.3


def test_sigma_horizon_returns_none_when_insufficient():
    assert sigma_horizon_per_step(_bars(10, 15, 0.002), 15, 15) is None
    daily = _bars(260, 24 * 60, 0.02)
    assert sigma_horizon_per_step(daily, 15, 15) is None  # no 15-minute pairs in daily data


# --- new: rnum (indicators._r / data_sources._num) -------------------------------------------------------------

def test_rnum_matches_old_rounding():
    assert S.rnum(1234.5678) == 1234.57          # ≥ 1000 → 2 dp
    assert S.rnum(12.345678) == 12.3457          # else 4 dp
    assert S.rnum(12.345678, 1) == 12.3
    assert S.rnum(-1500.25) == -1500.25
    for missing in (None, float("nan"), float("inf"), "x", np.nan, pd.NA):
        assert S.rnum(missing) is None
    assert S.rnum("1.5") == 1.5                  # _num accepted numeric strings


# --- D7: one bootstrap count, stored with the result --------------------------------------------------------------

def test_bootstrap_count_matches_settings_and_is_stored():
    from core.config import load_settings

    assert S.N_BOOT == load_settings().evaluation.bootstrap_samples == 1000
    m = S.metric(0.5, n=40, lo=0.4, hi=0.6, n_boot=S.N_BOOT).to_dict()
    assert m["n_boot"] == 1000 and m["label"] == "ok"
    assert S.metric(0.5, n=40).to_dict()["n_boot"] is None       # no bootstrap behind this number
