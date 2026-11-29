"""Pinball loss, ported from Funny Oracle evaluation/metrics.py::pinball (return units as in
report.prediction_quality)."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput

TAUS = {"p10": 0.1, "p50": 0.5, "p90": 0.9}


def pinball(q, y, tau: float) -> float:
    """Quantile (pinball) loss of quantile forecasts q at level tau."""
    d = np.asarray(list(y), dtype=float) - np.asarray(list(q), dtype=float)
    return float(np.mean(np.maximum(tau * d, (tau - 1) * d))) if len(d) else float("nan")


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    ret = [r["actual_price"] / r["price_now"] - 1 for r in rows]
    vals = {k: pinball([r[k] / r["price_now"] - 1 for r in rows], ret, tau) for k, tau in TAUS.items()} if rows else {}
    mean = float(np.mean(list(vals.values()))) if vals else None
    return AlgoOutput(values=vals, metric=S.metric(mean, len(rows), min_n=params.get("min_n", S.MIN_N),
                                                   note="mean of P10/P50/P90, return units").to_dict())
