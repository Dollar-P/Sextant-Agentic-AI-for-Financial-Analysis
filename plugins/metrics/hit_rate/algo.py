"""Hit rate, ported from Funny Oracle evaluation/metrics.py::hit_rate + report.prediction_quality (non-overlapping
samples, Wilson CI)."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def _arr(x) -> np.ndarray:
    return np.asarray(list(x), dtype=float)


def hit_rate(prob_up, up) -> tuple[int, int]:
    """(hits, n) with predicted direction = P(up) > 0.5; exactly 0.5 is excluded (no call)."""
    p, y = _arr(prob_up), _arr(up)
    m = p != 0.5
    return int(((p[m] > 0.5) == (y[m] > 0.5)).sum()), int(m.sum())


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    if params["non_overlapping"]:
        keep = set(S.non_overlapping([(i, r.get("ticker"), r["created_at"], r["target_time"]) for i, r in enumerate(rows)]))
        rows = [r for i, r in enumerate(rows) if i in keep]
    k, n = hit_rate([r["prob_up"] for r in rows], [1.0 if r["actual_price"] > r["price_now"] else 0.0 for r in rows])
    lo, hi = S.wilson_ci(k, n)
    note = "Wilson 95 %" + (", non-overlapping" if params["non_overlapping"] else "")
    return AlgoOutput(metric=S.metric(k / n if n else None, n, lo, hi, min_n=params.get("min_n", S.MIN_N),
                                      note=note).to_dict())
