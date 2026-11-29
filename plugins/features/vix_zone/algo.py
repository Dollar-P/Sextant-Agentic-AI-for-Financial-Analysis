"""VIX zone (new, MIGRATION D4)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    d = inputs.payloads.get("get_sentiment") or {}
    v, avg = d.get("vix"), d.get("vix_3m_avg")
    if v is None:
        return AlgoOutput(values={"vix": None, "vix_vs_3m_avg_pct": None, "vix_zone": "n/a"})
    zone = ("calm" if v < params["calm"] else "normal" if v < params["elevated"] else
            "elevated" if v < params["extreme"] else "extreme")
    return AlgoOutput(values={"vix": v, "vix_vs_3m_avg_pct": rnum((v / avg - 1) * 100, 2) if avg else None,
                              "vix_zone": zone})
