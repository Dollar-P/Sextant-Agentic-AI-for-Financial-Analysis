"""Graham number: √(multiplier × EPS × BVPS), with EPS = price / trailing P/E and BVPS = price / P/B (get_fundamentals).
Undefined (n/a) for losses or negative book value."""
from __future__ import annotations

import math

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum

NA = {"eps": None, "bvps": None, "graham_number": None, "margin_of_safety_pct": None, "graham_label": "n/a"}


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    f = inputs.payloads.get("get_fundamentals") or {}
    price, pe, pb = f.get("price"), f.get("pe_trailing"), f.get("price_to_book")
    if not price or not pe or not pb or pe <= 0 or pb <= 0:
        return AlgoOutput(values=dict(NA))
    eps, bvps = price / pe, price / pb
    g = math.sqrt(params["multiplier"] * eps * bvps)
    mos = (g / price - 1) * 100
    return AlgoOutput(values={"eps": rnum(eps), "bvps": rnum(bvps), "graham_number": rnum(g, 2),
                              "margin_of_safety_pct": rnum(mos, 2),
                              "graham_label": "below_graham" if price < g else "above_graham"})
