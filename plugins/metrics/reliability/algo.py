"""Reliability curve, ported unchanged from Funny Oracle evaluation/metrics.py::reliability."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def reliability(p, y, bins: int = 10) -> list[dict]:
    """Calibration curve: per probability bin, mean predicted vs observed frequency."""
    p, y = np.asarray(list(p), dtype=float), np.asarray(list(y), dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        m = (p >= edges[i]) & ((p < edges[i + 1]) if i < bins - 1 else (p <= edges[i + 1]))
        if m.any():
            out.append({"lo": float(edges[i]), "hi": float(edges[i + 1]), "n": int(m.sum()),
                        "mean_p": float(p[m].mean()), "freq": float(y[m].mean())})
    return out


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    curve = reliability([r["prob_up"] for r in rows], [1.0 if r["actual_price"] > r["price_now"] else 0.0 for r in rows],
                        params["bins"])
    return AlgoOutput(values={"bins": curve}, metric=S.metric(None, len(rows), min_n=params.get("min_n", S.MIN_N),
                                                              note="curve in values.bins").to_dict())
