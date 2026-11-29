"""Code-side consistency check (new; LOCAL_LLM.md design consequence): never ask the LLM whether it was consistent.
Key points tagged '▲ ' count as up, '▼ ' as down, '• ' (or untagged) as neutral."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def directions(points: list[str]) -> tuple[int, int]:
    up = sum(p.lstrip().startswith("▲") for p in points)
    down = sum(p.lstrip().startswith("▼") for p in points)
    return up, down


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    flags: list[str] = []
    for r in inputs.reports:
        if not r.ok or r.score == 0:
            continue
        up, down = directions(r.key_points)
        if up + down < params["min_tagged"] or up == down:
            continue
        majority = 1 if up > down else -1
        if (r.score > 0) != (majority > 0):
            flags.append("score_contradicts_key_points")
    return AlgoOutput(flags=sorted(set(flags)))
