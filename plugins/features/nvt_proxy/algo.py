"""NVT proxy = market cap / 24h volume (new, MIGRATION D4)."""
from __future__ import annotations

from core.contracts import AlgoInputs, AlgoOutput
from core.stats import rnum


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    d = inputs.payloads.get("get_onchain_lite") or {}
    mc, vol = d.get("market_cap_usd"), d.get("volume_24h_usd")
    return AlgoOutput(values={"nvt_proxy": rnum(mc / vol, 2) if mc and vol else None})
