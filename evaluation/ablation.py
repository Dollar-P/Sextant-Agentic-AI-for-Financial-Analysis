"""Ablation from stored runs — no extra LLM calls. Ported from Funny Oracle evaluation/ablation.py.

From one stored run we rebuild what simpler systems would have said:
    full             the stored primary forecast
    team_no_debate   S = S_raw (weighted analysts, no judge adjustment)
    single:<agent>   S = that analyst's score
    drop:<agent>     S = weighted score without that analyst (leave-one-out), judge adjustment kept
Variant forecasts use the closed-form analytic_gbm with the run's stored σ per step and steps, so only the score
changes between variants (as in Funny Oracle).
"""
from __future__ import annotations

from core.registry import default_registry


def _weighted(scores: dict[str, tuple[float, float]], weights: dict[str, float]) -> float:
    return default_registry().get("aggregator", "weighted_mean").module.weighted_score(scores, weights)


def variant_score(run: dict, name: str) -> float | None:
    """run: {s_raw, s_final, adjustment, weights, reports: [{agent, score, confidence, error}]}"""
    ok = {r["agent"]: r for r in run["reports"] if not r.get("error")}
    if name == "full":
        return run["s_final"]
    if name == "team_no_debate":
        return run["s_raw"] if ok else None
    if name.startswith("single:"):
        a = ok.get(name.split(":", 1)[1])
        return None if a is None else a["score"]
    if name.startswith("drop:"):
        rest = {k: (r["score"], r["confidence"]) for k, r in ok.items() if k != name.split(":", 1)[1]}
        if not rest:
            return None
        return max(-1.0, min(1.0, _weighted(rest, run["weights"]) + (run.get("adjustment") or 0.0)))
    raise ValueError(name)


def variant_names(runs: list[dict]) -> list[str]:
    present = sorted({r["agent"] for run in runs for r in run["reports"] if not r.get("error")})
    return ["full", "team_no_debate", *[f"single:{a}" for a in present], *[f"drop:{a}" for a in present]]


def variant_prob_up(run: dict, name: str, lam: float = 0.5) -> float | None:
    """P(up) of the variant: the stored primary for `full`, else analytic_gbm with the run's σ and steps."""
    if name == "full":
        return run["prob_up"]
    s = variant_score(run, name)
    if s is None:
        return None
    analytic = default_registry().get("forecaster", "analytic_gbm").module.analytic_forecast
    return analytic(run["price_now"], run["sigma_per_step"], run["steps"], s, lam).prob_up
