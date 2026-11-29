"""Per-agent accuracy, ported from Funny Oracle evaluation/report.py::_per_agent (same definition as the
scoreboard leaderboard: sign(score) vs outcome, score 0 and failed reports excluded)."""
from __future__ import annotations

from core import stats as S
from core.contracts import AlgoInputs, AlgoOutput


def compute(inputs: AlgoInputs, params: dict) -> AlgoOutput:
    by: dict[str, list[tuple[int, int]]] = {}
    for row in inputs.forecasts:
        if row.get("actual_price") is None:
            continue
        up = 1 if row["actual_price"] > row["price_now"] else 0
        for r in row.get("reports") or []:
            if not r.get("error") and r.get("score"):
                by.setdefault(r["agent"], []).append((1 if r["score"] > 0 else 0, up))
    per = {}
    for agent, v in sorted(by.items()):
        k = sum(1 for d, u in v if d == u)
        lo, hi = S.wilson_ci(k, len(v))
        per[agent] = S.metric(k / len(v), len(v), lo, hi, min_n=params.get("min_n", S.MIN_N),
                              note="sign(score) vs outcome, Wilson 95 %").to_dict()
    total = sum(m["n"] for m in per.values())
    return AlgoOutput(values={"agents": per}, metric=S.metric(None, total, min_n=params.get("min_n", S.MIN_N),
                                                              note="per agent in values.agents").to_dict())
