"""Template metric: returns core.stats.Metric as a dict (value, n, lo, hi, sufficient, label)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import metric


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    rows = [r for r in inputs.forecasts if r.get("actual_price")]
    errs = [abs(r["p50"] / r["actual_price"] - 1) * 100 for r in rows]
    value = sum(errs) / len(errs) if errs else None
    return AlgoOutput(metric=metric(value, len(errs), min_n=params.get("min_n", 30)).to_dict())
