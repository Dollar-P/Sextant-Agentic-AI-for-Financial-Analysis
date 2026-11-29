"""MockRunner (ported in spirit from Funny Oracle api/mock_runner.py): replay a *stored* run as a timed live event
stream. No LLM, no cost, no writes. The stream uses the same event types as a live run (core.events.EVENT_TYPES) and
is marked `replay_of=<run_id>`.

Timing is scaled by MOCK_SPEED (env; 0 = instant): tool calls 0.3-0.9 s, agents 3-8 s in parallel, debate ~2 s.
Deterministic per replay (seeded RNG).
"""
from __future__ import annotations

import asyncio
import os
import random

from api.queries import run_detail


def speed() -> float:
    try:
        return float(os.environ.get("MOCK_SPEED", "1"))
    except ValueError:
        return 1.0


def timeline(d: dict, seed: int = 0) -> list[tuple[float, dict]]:
    """[(t_seconds, event without envelope)] for one stored run (api.queries.run_detail output)."""
    rng = random.Random(seed)
    run, out = d["run"], []

    def at(t: float, type_: str, **kw):
        out.append((round(t, 3), {"type": type_, **kw}))

    reports = d["reports"]
    at(0, "run_started", ticker=run["ticker"], asset_type=run["asset_type"], mode=run["mode"], horizon=run["horizon"],
       models=run["models"], agents=[r["agent"] for r in reports], weights=d["scores"]["weights"], est_cost_usd=0.0,
       mock=True, replay_of=run["run_id"], pipeline=run["pipeline_id"], tags=run["tags"],
       created_at=run["created_at"], target_time=run["target_time"])
    t = 0.3
    for name in ("price_and_sigma", "data_quality"):
        at(t, "stage", name=name)
        t += 0.3
    if run["mode"] == "swing":
        at(t, "stage", name="news")
        t += 0.8
        if d["news"]:
            at(t, "news_brief", bullets=d["news"].get("bullets", []), links=d["news"].get("links", []))
            t += 0.4
    at(t, "stage", name="analysts")
    t0, ends = t + 0.2, []
    for i, r in enumerate(reports):
        start = t0 + i * 0.25
        at(start, "agent_started", agent=r["agent"])
        c = start + rng.uniform(0.3, 0.8)
        for tc in r.get("trace") or []:
            at(c, "tool_call", agent=r["agent"], tool=tc.get("tool"), args=tc.get("args") or {})
            c += rng.uniform(0.3, 0.9)
            at(c, "tool_result", agent=r["agent"], tool=tc.get("tool"), ms=tc.get("latency_ms"),
               bytes=tc.get("result_bytes"), ok=tc.get("error") is None, error=tc.get("error"),
               snapshot_id=tc.get("snapshot_id"))
            c += rng.uniform(0.2, 0.6)
        end = max(c + 0.4, start + rng.uniform(3, 8))
        if r.get("error"):
            at(end, "agent_failed", agent=r["agent"], reason="error", detail=r["error"])
        else:
            at(end, "agent_done", agent=r["agent"], report=r)
        ends.append(end)
    t = max(ends or [t0]) + 0.5
    at(t, "stage", name="aggregate")
    at(t + 0.2, "aggregate", s_raw=d["scores"]["s_raw"], weights=d["scores"]["weights"],
       present=[r["agent"] for r in reports if not r.get("error")])
    t += 1.0
    if d["debate"]:
        at(t, "stage", name="debate")
        t += 0.4
        for i, a in enumerate(d["debate"], 1):
            at(t, "debate_turn", side=a.get("side"), turn=i, turn_name=a.get("turn"), text=a.get("argument"))
            t += 2.0
    at(t, "stage", name="judge")
    t += 1.0
    at(t, "judge", verdict=d["verdict"], s_raw=d["scores"]["s_raw"], s_final=d["scores"]["s_final"],
       confidence=d["scores"]["confidence"])
    t += 0.6
    at(t, "stage", name="forecast")
    t += 0.5
    prim = next((f for f in d["forecasts"] if f["is_primary"]), None)
    if prim:
        at(t, "forecast", **{k: prim[k] for k in ("price_now", "p10", "p50", "p90", "prob_up", "steps", "step_label",
                                                  "sigma_per_step")},
           fan=prim["fan"], target_time=run["target_time"],
           baselines={f["forecaster"]: {k: f[k] for k in ("p10", "p50", "p90", "prob_up")}
                      for f in d["forecasts"] if not f["is_primary"]})
        t += 0.3
    at(t, "stage", name="done")
    at(t + 0.1, "run_done", experiment_id=run["experiment_id"], s_final=d["scores"]["s_final"], replay_of=run["run_id"],
       mock=True, forecast={k: prim[k] for k in ("price_now", "p10", "p50", "p90", "prob_up")} if prim else None)
    out.sort(key=lambda x: x[0])
    return out


async def play(run, stored_run_id: str, spd: float | None = None) -> None:
    d = await asyncio.to_thread(run_detail, stored_run_id)
    if d is None:
        raise ValueError(f"run {stored_run_id} not found")
    spd = speed() if spd is None else spd
    last = 0.0
    for t, ev in timeline(d, seed=int(run.run_id[:8], 16)):
        if spd > 0 and t > last:
            await asyncio.sleep((t - last) * spd)
        last = t
        await run.push(ev)
