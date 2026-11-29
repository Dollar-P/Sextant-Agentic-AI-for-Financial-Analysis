"""Brier score, ported from Funny Oracle evaluation/metrics.py::brier + report.prediction_quality (bootstrap CI,
seed 2). The bootstrap count is one setting (D7), stored on the metric."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def brier(p, y) -> float:
    p, y = np.asarray(list(p), dtype=float), np.asarray(list(y), dtype=float)
    return float(np.mean((p - y) ** 2)) if len(p) else float("nan")


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    p = np.array([r["prob_up"] for r in rows], dtype=float)
    y = np.array([1.0 if r["actual_price"] > r["price_now"] else 0.0 for r in rows])
    if not len(rows):
        return AlgoOutput(metric=S.metric(None, 0, n_boot=params["n_boot"]).to_dict(), values={"baseline": 0.25})
    est, lo, hi = S.block_bootstrap((p - y) ** 2, np.mean, n_boot=params["n_boot"], seed=params["seed"])
    return AlgoOutput(metric=S.metric(est, len(rows), lo, hi, min_n=params.get("min_n", S.MIN_N),
                                      note="block bootstrap 95 %", n_boot=params["n_boot"]).to_dict(),
                      values={"baseline": 0.25})
