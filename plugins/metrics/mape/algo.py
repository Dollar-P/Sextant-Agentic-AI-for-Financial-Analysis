"""MAPE, as computed in Funny Oracle core/scoreboard.py::metrics (a fraction, not %)."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def mape(p50, actual) -> float:
    p, a = np.asarray(list(p50), dtype=float), np.asarray(list(actual), dtype=float)
    return float((np.abs(p - a) / a).mean()) if len(a) else float("nan")


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    v = mape([r["p50"] for r in rows], [r["actual_price"] for r in rows])
    return AlgoOutput(metric=S.metric(v if rows else None, len(rows), min_n=params.get("min_n", S.MIN_N)).to_dict())
