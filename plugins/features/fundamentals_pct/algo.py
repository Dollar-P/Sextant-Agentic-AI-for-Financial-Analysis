"""Fraction fields of get_fundamentals as percent (×100, 2 dp). dividend_yield and debt_to_equity are already
percent-like in yfinance's output and are left out on purpose."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum

FIELDS = {"revenue_growth_yoy": "revenue_growth_yoy_pct", "earnings_growth_yoy": "earnings_growth_yoy_pct",
          "gross_margin": "gross_margin_pct", "operating_margin": "operating_margin_pct",
          "profit_margin": "profit_margin_pct", "roe": "roe_pct"}


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    f = inputs.payloads.get("get_fundamentals") or {}
    return AlgoOutput(values={out: (rnum(f[src] * 100, 2) if isinstance(f.get(src), (int, float)) else None)
                              for src, out in FIELDS.items()})
