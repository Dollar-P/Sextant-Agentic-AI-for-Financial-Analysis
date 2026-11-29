"""Real-yield change label (new, MIGRATION D4). get_macro already returns DFII10.chg_1m; this adds the label.
The change is the tool's fixed ~1-month window, not matched to the run horizon (see PROGRESS open questions)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def trend(chg, flat: float) -> str:
    if chg is None:
        return "n/a"
    return "rising" if chg >= flat else "falling" if chg <= -flat else "flat"


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    s = (inputs.payloads.get("get_macro") or {}).get("DFII10") or {}
    chg = s.get("chg_1m")
    return AlgoOutput(values={"dfii10": s.get("value"), "dfii10_chg_1m_pp": chg,
                              "real_yield_trend": trend(chg, params["flat_pp"])})
