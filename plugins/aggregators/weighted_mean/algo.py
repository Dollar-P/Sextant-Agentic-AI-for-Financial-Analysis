"""weighted_mean, ported unchanged from Funny Oracle quant/montecarlo.py::weighted_score."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def weighted_score(scores: dict[str, tuple[float, float]], weights: dict[str, float]) -> float:
    """S_raw = Σ(wᵢ·scoreᵢ·confᵢ) / Σ(wᵢ·confᵢ) over agents present (renormalizes for absentees)."""
    num = den = 0.0
    for agent, (score, conf) in scores.items():
        w = weights.get(agent, 0.0)
        num += w * score * conf
        den += w * conf
    return 0.0 if den <= 0 else max(-1.0, min(1.0, num / den))


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    ok = {r.agent: (r.score, r.confidence) for r in inputs.reports if r.ok}
    s = weighted_score(ok, inputs.context["weights"])
    return AlgoOutput(score=s, values={"present": sorted(ok)})
