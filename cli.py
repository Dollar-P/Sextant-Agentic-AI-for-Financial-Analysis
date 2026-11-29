"""Sextant command line.

    python cli.py run NVDA swing 1M --mock            # mock LLM (no model, no cost), live market data
    python cli.py run NVDA swing 1M --mock --offline  # also offline: recorded fixtures (tests/fixtures/sources)
    python cli.py run BTC-USD scalp 15m --provider gemini   # real models: costs money (budget guard applies)
    python cli.py evaluate                            # score every forecast whose target time has passed
    python cli.py report [--experiment N] [--save]    # evaluation report (docs/evaluation_plan.md v1)
    python cli.py import-legacy <path to Funny Oracle oracle.db>   # read-only; tagged legacy

Research and education only. Not financial advice.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _summary(ctx) -> str:
    from core import cost

    primary = next(v for v in ctx.forecasts.values() if v[1])[0]
    lines = [
        f"{ctx.ticker} · {ctx.mode} · {ctx.horizon}  run {ctx.run_id[:8]}  experiment {ctx.experiment_id}  "
        f"({ctx.elapsed_s:.1f}s, ${cost.run_cost(ctx.run_id):.4f}, models {ctx.models})",
        f"  {ctx.verdict.headline if ctx.verdict else '(no verdict)'}",
        f"  Now {primary.price_now:,.2f} | P10 {primary.p10:,.2f} | P50 {primary.p50:,.2f} | P90 {primary.p90:,.2f} | "
        f"P(up) {primary.prob_up:.0%} | conf {ctx.confidence:.2f}",
        f"  S_raw {ctx.s_raw:+.3f} → S_final {ctx.s_final:+.3f}; search={ctx.search_mode}; degraded={ctx.degraded or '-'}",
        "  Agents:",
    ]
    for r in ctx.reports:
        w = ctx.weights.get(r.agent, 0)
        lines.append(f"    {r.agent:<11} w={w:.2f} " + (f"{r.score:+.2f} ({r.confidence:.2f}) tools={len(r.trace)}"
                                                       f"{' flags=' + ','.join(r.flags) if r.flags else ''}"
                                                       if r.ok else f"absent: {r.error}"))
    lines.append("  Baselines: " + ", ".join(f"{k} P(up) {v[0].prob_up:.0%}" for k, v in ctx.forecasts.items() if not v[1]))
    lines.append("  Not investment advice.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description="Sextant")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one run of a pipeline")
    r.add_argument("ticker")
    r.add_argument("mode", choices=["swing", "scalp"])
    r.add_argument("horizon")
    r.add_argument("--pipeline", help="pipeline id (default: <mode>_default)")
    r.add_argument("--mock", action="store_true", help="mock LLM: no model, no cost")
    r.add_argument("--offline", action="store_true", help="recorded fixtures instead of live market data")
    r.add_argument("--provider", help="gemini | claude | openai_compat (local)")
    r.add_argument("--analyst-model")
    r.add_argument("--judge-model")
    r.add_argument("--seed", type=int)
    r.add_argument("--data-profile", choices=["legacy", "technical_enriched", "fundamental_enriched",
                   "macro_enriched", "news_enriched", "multi_source_full"])
    r.add_argument("--tag", action="append", choices=["smoke", "scheduled"], help="run tag (repeatable)")
    r.add_argument("--max-run-usd", type=float, help="stop the run before any call once it has spent this much")
    sub.add_parser("evaluate", help="evaluate due forecasts (fetches actual prices)")
    rp = sub.add_parser("report", help="evaluation report")
    rp.add_argument("--experiment", type=int)
    rp.add_argument("--save", action="store_true")
    li = sub.add_parser("import-legacy", help="import Funny Oracle predictions (read-only)")
    li.add_argument("path")
    a = ap.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    if getattr(a, "offline", False):
        os.environ["SEXTANT_FIXTURES"] = str(ROOT / "tests" / "fixtures" / "sources")
    if a.cmd == "evaluate":
        from evaluation.evaluator import evaluate_due

        print(f"evaluated runs: {evaluate_due()}")
        return 0
    if a.cmd == "report":
        from evaluation.report import build_report, save_report, to_markdown

        rep = build_report(a.experiment)
        print(to_markdown(rep))
        if a.save:
            print(f"saved report {save_report(rep)}")
        return 0
    if a.cmd == "import-legacy":
        import json

        from evaluation.legacy import import_legacy

        print(json.dumps(import_legacy(a.path), indent=1))
        return 0
    from core.cost import BudgetExceeded
    from core.execution_lock import ExecutionBusy, execution_owner
    from core.pipeline import run_pipeline
    from contextlib import nullcontext

    provider = "mock" if a.mock else a.provider
    models = {k: v for k, v in (("analyst", a.analyst_model), ("judge", a.judge_model)) if v}
    try:
        with nullcontext() if provider == "mock" else execution_owner():
            ctx = asyncio.run(run_pipeline(a.pipeline or f"{a.mode}_default", a.ticker, a.horizon, provider=provider,
                                           models=models or None, seed=a.seed, tags=a.tag,
                                           max_run_usd=a.max_run_usd, data_profile=a.data_profile))
    except ExecutionBusy as e:
        print(str(e))
        return 2
    except BudgetExceeded as e:
        print(f"Budget: {e}")
        return 2
    print(_summary(ctx))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
