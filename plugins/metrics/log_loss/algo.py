"""Log loss, ported unchanged from Funny Oracle evaluation/metrics.py::log_loss."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def log_loss(p, y, eps: float = 1e-12) -> float:
    p, y = np.clip(np.asarray(list(p), dtype=float), eps, 1 - eps), np.asarray(list(y), dtype=float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))) if len(p) else float("nan")


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    v = log_loss([r["prob_up"] for r in rows], [1.0 if r["actual_price"] > r["price_now"] else 0.0 for r in rows])
    return AlgoOutput(metric=S.metric(v if rows else None, len(rows), min_n=params.get("min_n", S.MIN_N)).to_dict())
