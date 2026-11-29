"""Band coverage, ported unchanged from Funny Oracle evaluation/metrics.py::band_coverage (target 80 %)."""
from __future__ import annotations

import numpy as np

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def band_coverage(lo, hi, y) -> float:
    lo, hi, y = (np.asarray(list(x), dtype=float) for x in (lo, hi, y))
    return float(((y >= lo) & (y <= hi)).mean()) if len(y) else float("nan")


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price") is not None]
    v = band_coverage([r["p10"] for r in rows], [r["p90"] for r in rows], [r["actual_price"] for r in rows])
    return AlgoOutput(values={"target": 0.80}, metric=S.metric(v if rows else None, len(rows),
                                                               min_n=params.get("min_n", S.MIN_N),
                                                               note="target 80 %").to_dict())
