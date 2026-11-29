"""Template aggregator. Failed agents (report.error set) are absent and dropped."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    ok = [r.score for r in inputs.reports if r.ok]
    s = sum(ok) / len(ok) if ok else 0.0
    return AlgoOutput(score=max(-1.0, min(1.0, s)))
