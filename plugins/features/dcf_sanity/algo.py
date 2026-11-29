"""DCF sanity check (new, MIGRATION D4).

Reverse Gordon model with next-year FCF = FCF·(1 + g): MC = FCF·(1 + g)/(r − g)  ⇒  g = (r·MC − FCF)/(MC + FCF).
A rough sanity check, not a valuation; thresholds are params.
"""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    f = inputs.payloads.get("get_fundamentals") or {}
    fcf, mc = f.get("free_cash_flow"), f.get("market_cap")
    if not fcf or not mc or mc <= 0:
        return AlgoOutput(values={"fcf_yield_pct": None, "implied_growth_pct": None, "label": "n/a"})
    y = fcf / mc * 100
    if fcf <= 0:
        return AlgoOutput(values={"fcf_yield_pct": rnum(y, 2), "implied_growth_pct": None, "label": "negative_fcf"})
    r = params["discount_rate"]
    g = (r * mc - fcf) / (mc + fcf) * 100
    label = "cheap" if y >= params["cheap_yield_pct"] else "expensive" if y <= params["expensive_yield_pct"] else "fair"
    return AlgoOutput(values={"fcf_yield_pct": rnum(y, 2), "implied_growth_pct": rnum(g, 2), "label": label})
