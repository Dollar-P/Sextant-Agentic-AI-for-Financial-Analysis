"""Dollar-index change label (new, MIGRATION D4). get_macro already returns DXY.chg_1m_pct; this adds the label."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    s = (inputs.payloads.get("get_macro") or {}).get("DXY") or {}
    chg, flat = s.get("chg_1m_pct"), params["flat_pct"]
    label = "n/a" if chg is None else "stronger" if chg >= flat else "weaker" if chg <= -flat else "flat"
    return AlgoOutput(values={"dxy": s.get("value"), "dxy_chg_1m_pct": chg, "dollar_trend": label})
