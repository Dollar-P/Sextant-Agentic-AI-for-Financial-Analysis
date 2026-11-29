"""Template check: deterministic, code-side (never ask the LLM whether it was consistent)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    bad = any(r.ok and len(r.key_points) < params["min_points"] for r in inputs.reports)
    return AlgoOutput(flags=["too_few_key_points"] if bad else [])
