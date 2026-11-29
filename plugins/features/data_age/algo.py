"""Data age vs horizon (new, MIGRATION D4)."""
from __future__ import annotations

from datetime import datetime, timezone

from core.contracts import AlgoInputs, AlgoOutput


def _dt(x) -> datetime:
    d = x if isinstance(x, datetime) else datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    c = inputs.context
    now, horizon_h = _dt(c["now"]), float(c["horizon_minutes"]) / 60
    ages, fresh = {}, {}
    for tool, as_of in sorted((c.get("as_of") or {}).items()):
        if as_of is None:
            continue
        h = round((now - _dt(as_of)).total_seconds() / 3600, 1)
        ages[tool] = h
        fresh[tool] = "stale_vs_horizon" if h > horizon_h else "fresh"
    return AlgoOutput(values={"age_hours": ages, "freshness": fresh, "any_stale": "stale_vs_horizon" in fresh.values()})
