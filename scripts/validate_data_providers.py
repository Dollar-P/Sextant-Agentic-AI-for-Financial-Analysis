"""Opt-in free/public provider validation. Uses a temporary DB and the scripted model."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.asset import classify
from core.data import transport
from core.data.providers import Router, utcnow

ASSETS = ("AAPL", "NVDA", "KO", "BTC-USD", "ETH-USD", "GC=F")


def main():
    load_dotenv(ROOT / ".env")
    if (transport().name != "live" or os.environ.get("SEXTANT_OFFLINE") == "1"
            or os.environ.get("SEXTANT_FIXTURES")):
        raise SystemExit("Use provider mode for live receipts.")
    os.environ["MOCK_SPEED"] = "0"
    from core.pipeline import run_pipeline

    now = utcnow()
    work = [
        ("sec", "statements", "AAPL"), ("sec", "statements", "NVDA"), ("sec", "filings", "KO"),
        ("yahoo", "bars", "NVDA"), ("yahoo", "news", "NVDA"), ("yahoo", "bars", "GC=F"),
        ("alpaca", "bars", "AAPL"), ("alpaca", "news", "NVDA"), ("stooq", "bars", "KO"),
        ("coinbase", "bars", "BTC-USD"), ("coinbase", "bars", "ETH-USD"),
        ("cboe", "volatility", "AAPL"), ("fred", "macro_series", "AAPL"),
        ("alfred", "macro_series", "AAPL"), ("fred_csv", "macro_series", "AAPL"),
        ("bls", "macro_series", "AAPL"), ("gdelt", "news", "NVDA"), ("fed_rss", "news", "AAPL"),
    ]

    def check(job):
        provider, capability, ticker = job
        cutoff = now - timedelta(days=60) if provider == "alfred" else None
        feed = "fred" if provider == "alfred" else provider
        router = Router()
        for name, policy in router.config.providers.items():
            router.config.providers[name] = policy.model_copy(update={"timeout_s": 4, "retries": 0})
        try:
            rows, errors = router.collect(capability, classify(ticker), cutoff=cutoff, feed=feed,
                                          ticker=ticker, series="CPIAUCSL", now=now)
            return {"provider": provider, "asset": ticker, "capability": capability, "rows": len(rows),
                    "errors": errors, "checked_at": now.isoformat()}
        except Exception as exc:
            return {"provider": provider, "asset": ticker, "capability": capability,
                    "rows": 0, "error_type": type(exc).__name__, "checked_at": now.isoformat()}

    with TemporaryDirectory(prefix="sextant-live-", ignore_cleanup_errors=True) as tmp:
        os.environ["SEXTANT_DB"] = str(Path(tmp) / "live-data-validation.db")
        import yfinance
        from core.store import connect

        yfinance.set_tz_cache_location(str(Path(tmp) / "yahoo-cache"))

        with connect():
            pass
        with ThreadPoolExecutor(max_workers=8) as pool:
            receipts = list(pool.map(check, work))
        for receipt in receipts:
            print(json.dumps(receipt), flush=True)
        if not any(r["rows"] for r in receipts):
            print("Pipeline verification blocked: no live endpoint supplied usable data.", flush=True)
            return 1
        checked_domains = set()
        for ticker in ASSETS:
            try:
                ctx = asyncio.run(run_pipeline("swing_default", ticker, "1M", provider="mock",
                                               data_profile="multi_source_full", tags=["smoke"], seed=7))
                coverage = {k: len(v.get("items", [])) for k, v in ctx.shared_evidence.items()}
                if ctx.ok_reports:
                    checked_domains.update(domain for domain, count in coverage.items() if count)
                print(json.dumps({"asset": ticker, "model": "scripted_mock", "agent_inputs": coverage,
                                  "reports": [report.agent for report in ctx.ok_reports]}), flush=True)
            except Exception as exc:
                print(json.dumps({"asset": ticker, "pipeline_error_type": type(exc).__name__}), flush=True)
        print(json.dumps({"domains_with_live_evidence_in_scripted_pipeline": sorted(checked_domains)}))
        return 0 if checked_domains == {"technical", "fundamental", "macro", "news"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
