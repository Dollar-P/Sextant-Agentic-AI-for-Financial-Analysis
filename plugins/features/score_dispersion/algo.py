"""Analyst score dispersion (new, MIGRATION D4). Computed from stored reports, no LLM call."""
from __future__ import annotations

import statistics

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    s = [r.score for r in inputs.reports if r.ok]
    if not s:
        return AlgoOutput(values={"score_std": None, "score_range": None, "n_bullish": 0, "n_bearish": 0,
                                  "agreement": "n/a"})
    bull, bear = sum(x > 0 for x in s), sum(x < 0 for x in s)
    rng = max(s) - min(s)
    agreement = "agree" if not (bull and bear) else "split" if rng >= params["split_range"] else "mixed"
    return AlgoOutput(values={"score_std": rnum(statistics.pstdev(s), 3), "score_range": rnum(rng, 3),
                              "n_bullish": bull, "n_bearish": bear, "agreement": agreement})
