"""Gap to analyst targets (new, MIGRATION D4). Null when price or a target is missing."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def _gap(price, target):
    return rnum((target / price - 1) * 100, 2) if price and target else None


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    f = inputs.payloads.get("get_fundamentals") or {}
    p = f.get("price")
    return AlgoOutput(values={"pct_to_target_mean": _gap(p, f.get("analyst_target_mean")),
                              "pct_to_target_low": _gap(p, f.get("analyst_target_low")),
                              "pct_to_target_high": _gap(p, f.get("analyst_target_high")),
                              "n_analysts": f.get("num_analysts")})
