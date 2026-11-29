"""Monte Carlo (GBM) price forecast anchored on historical volatility — ported unchanged from Funny Oracle
quant/montecarlo.py::simulate.

σ      = stdev of log returns over the lookback (per bar)   [core.stats.sigma_per_bar / sigma_horizon_per_step]
μ_adj  = S_final · λ · σ / √T per step   → total median shift = S·λ·σ·√T  (= S·λ σ_horizon)
paths  = 10,000 log-normal paths, no historical drift (μ_base = 0)

Increments are N(μ_adj, σ) in log space without the −σ²/2 Itô term, so S=0 gives a median exactly at today's price
and P(up) ≈ 50% — the "no edge" baseline. Same seed → same output as Funny Oracle (golden test).
"""
from __future__ import annotations

import math

import numpy as np

from core.contracts import AlgoInputs, AlgoOutput, Forecast


def simulate(price_now: float, sigma: float, steps: int, s_final: float, *, lam: float = 0.5,
             paths: int = 10_000, step_label: str = "bar", seed: int | None = None,
             fan_points: int = 100) -> Forecast:
    if price_now <= 0 or sigma <= 0 or steps <= 0:
        raise ValueError("price_now, sigma and steps must be positive")
    s = max(-1.0, min(1.0, float(s_final)))
    mu = s * lam * sigma / math.sqrt(steps)
    rng = np.random.default_rng(seed)
    log_paths = np.cumsum(rng.normal(mu, sigma, size=(paths, steps)), axis=1)
    prices = price_now * np.exp(log_paths)
    final = prices[:, -1]
    p10, p50, p90 = np.percentile(final, [10, 50, 90])

    pct = np.percentile(prices, [10, 50, 90], axis=0)  # shape (3, steps)
    idx = np.unique(np.linspace(0, steps - 1, min(steps, fan_points)).round().astype(int))
    fan = {
        "step": [0] + [int(i) + 1 for i in idx],
        "p10": [price_now] + [float(x) for x in pct[0, idx]],
        "p50": [price_now] + [float(x) for x in pct[1, idx]],
        "p90": [price_now] + [float(x) for x in pct[2, idx]],
    }
    return Forecast(
        price_now=float(price_now), p10=float(p10), p50=float(p50), p90=float(p90),
        prob_up=float((final > price_now).mean()), sigma_per_step=float(sigma), steps=int(steps),
        step_label=step_label, fan=fan,
    )


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    fc = simulate(float(c["price_now"]), float(c["sigma_per_step"]), int(c["steps"]), float(c.get("s_final", 0.0)),
                  lam=params["lambda"], paths=params["paths"], step_label=c.get("step_label", "bar"),
                  seed=params["seed"], fan_points=params["fan_points"])
    return AlgoOutput(forecast=fc, values={"s_final": max(-1.0, min(1.0, float(c.get("s_final", 0.0))))})
