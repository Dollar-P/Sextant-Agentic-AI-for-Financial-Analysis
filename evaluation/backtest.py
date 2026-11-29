"""Forecast backtester for the no-LLM forecasters (baselines and quant_only). New code: Funny Oracle's
evaluation/backtest.py was a portfolio/trading engine, which is out of scope for v1.

What carries over:
- **`PointInTimeView`** (unchanged): a forecaster sees only bars ≤ the decision bar. `test_no_lookahead` and
  `test_leak_detector_works` prove that no future bar is visible.
- **The speed target:** 3 years × 3 assets × 1,000 random runs in < 60 s.

For every decision bar i (from `warmup_bars`, every `step` bars, while bar i + horizon exists):
    σ_step   = stdev of daily log returns over the last `sigma_lookback` returns of the view
    forecast = forecaster plugin(context: price_now, sigma_per_step, steps, mode, close, signals)
    outcome  = close[i + horizon]          (read by the engine only, never handed to the forecaster)

Results are scored with the metric plugins (hit_rate, brier, band_coverage, pinball).

`random_distribution` is the null model: 1,000 seeded runs of a random-direction forecaster with the same fixed
tilt as the baselines (D1). It gives the percentile of a baseline's Brier score and hit rate among chance results.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd

from core.contracts import AlgoInputs
from core.registry import Registry, default_registry
from core.stats import phi

UTC = "UTC"


class PointInTimeView:
    """Read-only view of one ticker's bars up to and including bar i (the decision bar).
    Ported unchanged from Funny Oracle evaluation/backtest.py."""

    __slots__ = ("_df", "_close", "_i")

    def __init__(self, df: pd.DataFrame, close: np.ndarray, i: int):
        self._df, self._close, self._i = df, close, i

    @property
    def i(self) -> int:
        return self._i

    @property
    def ts(self) -> pd.Timestamp:
        return self._df.index[self._i]

    @property
    def close(self) -> np.ndarray:
        return self._close[: self._i + 1]

    @property
    def df(self) -> pd.DataFrame:
        return self._df.iloc[: self._i + 1]


@dataclass
class BacktestConfig:
    start: str | None = None                       # first decision date (warm-up bars before it are allowed)
    horizon_bars: dict[str, int] = field(default_factory=lambda: {"stock": 21, "gold": 21, "crypto": 30})  # 1M
    warmup_bars: int = 260                         # SMA200 + label history
    sigma_lookback: int = 252                      # ≈ 1y of daily returns (settings sigma.lookback.swing)
    step: int = 1                                  # decide every `step` bars
    mode: str = "swing"
    indicator_bars: int = 260                      # quant_only computes labels on the last N bars (old QuantOnly)

    def hb(self, asset_type: str) -> int:
        return self.horizon_bars[asset_type]


Forecaster = Callable[[PointInTimeView, dict], dict | None]


def plugin_forecaster(plugin_id: str, params: dict | None = None, registry: Registry | None = None,
                      cfg: BacktestConfig | None = None) -> Forecaster:
    """Wrap a forecaster plugin as fn(view, ctx) → forecast dict. quant_only gets the get_indicators signals."""
    reg = registry or default_registry()
    p = reg.get("forecaster", plugin_id)
    if p is None:
        raise KeyError(f"forecaster {plugin_id!r} is not loaded")
    from core.experiments import resolve_params

    prm = resolve_params(p.manifest, params)
    needs_signals = plugin_id == "quant_only"
    bundle = reg.get("source", "get_indicators").module if needs_signals else None
    n_ind = (cfg or BacktestConfig()).indicator_bars

    def fn(view: PointInTimeView, ctx: dict) -> dict | None:
        c = dict(ctx, close=view.close)
        if needs_signals:
            c["signals"] = bundle.compute_bundle(view.df.tail(n_ind), "1d", reg)["signals"]
        fc = p.module.compute(AlgoInputs(context=c), prm).forecast
        return None if fc is None else fc.model_dump(exclude={"fan"})

    fn.name = plugin_id  # type: ignore[attr-defined]
    return fn


def _sigma(close: np.ndarray, lookback: int) -> float:
    c = close[-(lookback + 1):]
    r = np.diff(np.log(c))
    r = r[np.isfinite(r)]
    return float(r.std(ddof=1)) if len(r) >= 10 else float("nan")


def _decision_indices(df: pd.DataFrame, h: int, cfg: BacktestConfig) -> list[int]:
    n = len(df)
    first = cfg.warmup_bars
    if cfg.start:
        start = pd.Timestamp(cfg.start, tz="UTC")
        first = max(first, int(np.searchsorted(df.index.values, start.to_datetime64())))
    return list(range(first, n - h, cfg.step))


@dataclass
class BacktestResult:
    name: str
    rows: list[dict]

    def summary(self, n_boot: int = 1000, registry: Registry | None = None) -> dict:
        return score(self.rows, n_boot, registry)


def run_backtest(forecaster: Forecaster, data: dict[str, tuple[str, pd.DataFrame]], cfg: BacktestConfig,
                 name: str | None = None) -> BacktestResult:
    rows: list[dict] = []
    for ticker, (asset_type, df) in data.items():
        close = df["Close"].to_numpy(dtype=float)
        h = cfg.hb(asset_type)
        for i in _decision_indices(df, h, cfg):
            view = PointInTimeView(df, close, i)
            vc = view.close
            sigma = _sigma(vc, cfg.sigma_lookback)
            if not math.isfinite(sigma) or sigma <= 0:
                continue
            ctx = {"price_now": float(vc[-1]), "sigma_per_step": sigma, "steps": h, "mode": cfg.mode,
                   "asset_type": asset_type, "step_label": "1d"}
            fc = forecaster(view, ctx)
            if fc is None:
                continue
            rows.append({**fc, "ticker": ticker, "i": i, "created_at": df.index[i], "target_time": df.index[i + h],
                         "actual_price": float(close[i + h])})       # the engine reads the outcome, not the forecaster
    return BacktestResult(name or getattr(forecaster, "name", "forecaster"), rows)


def score(rows: list[dict], n_boot: int = 1000, registry: Registry | None = None) -> dict:
    """Forecast quality via the metric plugins (same code as forward evaluation)."""
    reg = registry or default_registry()
    out: dict[str, Any] = {"n": len(rows)}
    for mid, extra in (("hit_rate", {}), ("brier", {"n_boot": n_boot}), ("band_coverage", {}), ("pinball", {})):
        p = reg.get("metric", mid)
        prm = {**p.manifest.default_params(), **extra, "min_n": p.manifest.min_n}
        res = p.module.compute(AlgoInputs(forecasts=rows), prm)
        out[mid] = res.metric
        if res.values:
            out[f"{mid}_detail"] = res.values
    return out


def random_distribution(data: dict[str, tuple[str, pd.DataFrame]], cfg: BacktestConfig, n_runs: int = 1000,
                        tilt: float = 0.25, seed: int = 0) -> list[dict]:
    """Null model: per run, every decision gets a random direction ±1 (seeded), P(up) = Φ(±tilt) as for the D1
    baselines. Returns per-run Brier and hit rate on the same decision points as run_backtest."""
    y = []
    for _ticker, (asset_type, df) in data.items():
        close = df["Close"].to_numpy(dtype=float)
        h = cfg.hb(asset_type)
        idx = np.array(_decision_indices(df, h, cfg), dtype=int)
        y.append((close[idx + h] > close[idx]).astype(float))
    up = np.concatenate(y) if y else np.array([])
    rng = np.random.default_rng(seed)
    signs = rng.choice(np.array([-1.0, 1.0]), size=(n_runs, len(up)))
    p_up = np.where(signs > 0, phi(tilt), 1 - phi(tilt))
    brier = ((p_up - up) ** 2).mean(axis=1)
    hit = ((signs > 0) == (up > 0.5)).mean(axis=1)
    return [{"seed": seed * 1_000_003 + k, "run": k, "brier": float(b), "hit_rate": float(h)}
            for k, (b, h) in enumerate(zip(brier, hit))]
