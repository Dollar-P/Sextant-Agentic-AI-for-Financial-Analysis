"""MVRV proxy = price / 200-week SMA (new, MIGRATION D4). The % gap already exists as pct_vs_sma.sma200 of the
1wk get_indicators payload; this adds the ratio and a label."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    d = inputs.payloads.get("get_indicators") or {}
    last, sma200 = d.get("last"), (d.get("sma") or {}).get("sma200")
    if d.get("interval") not in (None, "1wk") or not last or not sma200:
        return AlgoOutput(values={"mvrv_proxy_ratio": None, "mvrv_proxy_label": "n/a"})
    ratio = last / sma200
    b = params["near_band"]
    label = "above" if ratio > 1 + b else "below" if ratio < 1 - b else "near"
    return AlgoOutput(values={"mvrv_proxy_ratio": rnum(ratio, 3), "mvrv_proxy_label": label})
