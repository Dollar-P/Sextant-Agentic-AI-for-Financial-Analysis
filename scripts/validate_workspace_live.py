"""Opt-in real-data and managed Gemini validation with a separate tracked USD 2 ledger."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from dotenv import load_dotenv

from ui_smoke import ROOT, free_port, stop, wait_for_api

ASSETS = ("PAM", "AAPL", "NVDA", "BTC-USD", "GC=F")


def request(url, *, body=None, headers=None, timeout=8):
    options = dict(headers or {})
    data = None
    if body is not None:
        options["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    try:
        with urlopen(Request(url, data=data, headers=options), timeout=timeout) as response:
            return response.status, response.read(25_000_000)
    except HTTPError as exc:
        return exc.code, b""
    except (URLError, OSError):
        return None, b""


def workspace_row(base, asset, view):
    from urllib.parse import quote

    status, body = request(f"{base}/api/assets/{quote(asset, safe='')}/workspace/{view}", timeout=75)
    doc = json.loads(body) if status == 200 else {}
    return {"asset": asset, "view": view, "http_status": status,
            "data_mode": doc.get("data_mode"), "providers": doc.get("providers", [])}


def model_preflight(key):
    if not key:
        return None
    status, _ = request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                        headers={"x-goog-api-key": key}, timeout=6)
    return status


def main():
    load_dotenv(ROOT / ".env")
    key = os.environ.get("GEMINI_API_KEY")
    out = ROOT / "docs" / "presentation" / "validation"
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "budget_usd": 2.0,
               "credential_present": bool(key), "gemini_model_list_status": model_preflight(key),
               "workspace_checks": [], "runs": [], "tracked_total_usd": 0.0, "inference_requests": 0}
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="sextant-workspace-live-", ignore_cleanup_errors=True) as tmp:
        env = os.environ.copy()
        env.pop("SEXTANT_FIXTURES", None)
        env.update(SEXTANT_OFFLINE="0", SEXTANT_ANALYSIS_ENABLE="1", SEXTANT_ANALYSIS_GEMINI_SOFT_STOP="1",
                   SEXTANT_DB=str(Path(tmp) / "validation.db"), BUDGET_BASIS="tracked")
        env["USD_THB"] = env.get("USD_THB", "33")
        env["BUDGET_THB"] = str(2 * float(env["USD_THB"]))
        # If external connectivity is unavailable, collect targeted endpoint receipts
        # without starting billable inference or launching the full data matrix.
        if receipt["gemini_model_list_status"] is None:
            hosts = {
                "sec": "https://data.sec.gov/submissions/CIK0001469395.json",
                "alpaca": "https://data.alpaca.markets/v2/stocks/PAM/bars",
                "fred": "https://api.stlouisfed.org/fred/series/observations",
                "bls": "https://api.bls.gov/publicAPI/v2/timeseries/data/LNS14000000",
                "cboe": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
                "stooq": "https://stooq.com/q/d/l/?s=pam.us&i=d",
                "gdelt": "https://api.gdeltproject.org/api/v2/doc/doc",
                "fed_rss": "https://www.federalreserve.gov/feeds/press_all.xml",
                "yahoo": "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF",
            }
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=6) as pool:
                receipt["provider_preflight"] = dict(zip(hosts, pool.map(lambda url: request(url, timeout=5)[0], hosts.values())))
            receipt["status"] = "connection_blocked" if key else "gemini_credentials_missing"
        else:
            server = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_analysis.py"), "--port", str(port)],
                                      cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                health = wait_for_api(base)
                if not health:
                    receipt["status"] = "launcher_unavailable"
                elif health.get("offline"):
                    receipt["status"] = "launcher_in_fixture_mode"
                else:
                    from concurrent.futures import ThreadPoolExecutor

                    targets = [(asset, view) for asset in ASSETS for view in
                               (("overview", "technical", "fundamentals", "news") if asset in {"PAM", "AAPL", "NVDA"}
                                else ("technical", "fundamentals", "macro"))]
                    with ThreadPoolExecutor(max_workers=3) as pool:
                        receipt["workspace_checks"] = list(pool.map(lambda item: workspace_row(base, *item), targets))
                    if receipt["gemini_model_list_status"] == 200:
                        for ticker in ("PAM", "NVDA"):
                            if not run_committee(base, ticker, out, receipt):
                                break
                    receipt["status"] = "finished_with_receipts"
            finally:
                stop(server)
    (out / "live-validation.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=True))
    return 0 if len(receipt["runs"]) == 2 and all(r.get("report_saved") for r in receipt["runs"]) else 1


def run_committee(base, ticker, out, receipt):
    headers = {"Origin": base}
    selection = {"ticker": ticker, "mode": "swing", "horizon": "1W", "profile_id": "gemini-swing",
                 "pipeline_id": "swing_default", "purpose": "smoke", "data_profile": "multi_source_full"}
    status, body = request(base + "/api/analysis/preview", body=selection, headers=headers)
    result = {"ticker": ticker, "preview_status": status}
    receipt["runs"].append(result)
    if status != 200:
        return False
    terms = json.loads(body)
    result.update({key: terms[key] for key in ("models", "estimated_usd", "budget_ok")})
    if not terms["budget_ok"] or receipt["tracked_total_usd"] + terms["estimated_usd"] >= 2:
        return False
    status, body = request(base + "/api/analysis/jobs", headers=headers,
                           body={"preview_id": terms["preview_id"], "confirmed": True, "request_id": str(uuid4())})
    result["admission_status"] = status
    if status not in (200, 201, 202):
        return False
    run_id = json.loads(body)["run_id"]
    result["run_id"] = run_id
    end = monotonic() + 420
    job = {}
    while monotonic() < end:
        code, raw = request(base + "/api/analysis/jobs/" + run_id)
        if code == 200:
            job = json.loads(raw)
            if job.get("state") not in {"queued", "running"}:
                break
        sleep(2)
    result["state"] = job.get("state")
    result["billing_uncertain"] = job.get("billing_uncertain")
    result["tracked_usd"] = job.get("tracked_usd", 0) or 0
    result["requests"] = job.get("recorded_calls", 0) or 0
    receipt["tracked_total_usd"] += result["tracked_usd"]
    receipt["inference_requests"] += result["requests"]
    code, raw = request(base + "/api/runs/" + run_id)
    report = json.loads(raw) if code == 200 else {}
    if report.get("run"):
        result.update(report_saved=True, telemetry=report.get("telemetry"), news_state=report.get("news_state"),
                      research_data=report.get("research_data"), elapsed_s=report["run"].get("elapsed_s"))
        code, bundle = request(base + "/api/runs/" + run_id + "/export")
        if code == 200:
            (out / f"{ticker.lower()}-live-{run_id}.zip").write_bytes(bundle)
    return result.get("state") in {"completed", "partial"} and not result.get("billing_uncertain")


if __name__ == "__main__":
    raise SystemExit(main())
