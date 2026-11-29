"""Capture the actual app using reviewed offline and archived live evidence."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.etree import ElementTree

from ui_smoke import COPY, ROOT, free_port, stop, wait_for_api

sys.path.insert(0, str(ROOT))

from core.data.fixture_transport import http_key
from core.data.news import ALPACA_NEWS, FED_RSS
from core.data.sec import DATA, TICKERS

OUT = ROOT / "docs" / "presentation"
ARCHIVE = ROOT.parent / "sextant_report.zip"
USER_DB = ROOT / "data" / "research_v2.db"


def put(folder, name, payload):
    (folder / f"{name}.json").write_text(json.dumps({"payload": payload}, ensure_ascii=False), encoding="utf-8")


def http(folder, url, params=None, data=None, text=None):
    put(folder, http_key(url, params), {"json": data, "text": text})


def sec_examples(folder):
    # Transcribed values from each issuer's linked filing, in original unit.
    # Comparative facts were published together with the latest filing.
    examples = {
        "PAM": {
            "cik": 1469395, "form": "20-F", "taxonomy": "ifrs-full", "acc": "0001292814-26-002185",
            "accepted": "2026-04-09T10:21:24Z",
            "dates": [("2025-01-01", "2025-12-31"), ("2024-01-01", "2024-12-31")],
            "facts": {"Revenue": [1998, 1876], "GrossProfit": [629, 597],
                      "ProfitLossFromOperatingActivities": [503, 440],
                      "ProfitLossAttributableToOwnersOfParent": [377, 619],
                      "NetCashFlowsFromUsedInOperatingActivities": [778, 435]},
            "instant": {"CashAndCashEquivalents": [725, 738]},
        },
        "AAPL": {
            "cik": 320193, "form": "10-K", "taxonomy": "us-gaap", "acc": "0000320193-25-000079",
            "accepted": "2025-10-31T10:01:27Z",
            "dates": [("2024-09-29", "2025-09-27"), ("2023-10-01", "2024-09-28"), ("2022-09-25", "2023-09-30")],
            "facts": {"RevenueFromContractWithCustomerExcludingAssessedTax": [416161, 391035, 383285],
                      "OperatingIncomeLoss": [133050, 123216, 114301],
                      "NetIncomeLoss": [112010, 93736, 96995]},
            "instant": {"StockholdersEquity": [73733, 56950, 62146]},
        }
    }
    http(folder, TICKERS, data={i: {"ticker": ticker, "cik_str": doc["cik"]}
                               for i, (ticker, doc) in enumerate(examples.items())})
    for issuer in examples.values():
        cik, acc, form = issuer["cik"], issuer["acc"], issuer["form"]
        http(folder, f"{DATA}/submissions/CIK{cik:010}.json", data={"filings": {"recent": {
            "accessionNumber": [acc], "form": [form], "reportDate": [issuer["dates"][0][1]],
            "acceptanceDateTime": [issuer["accepted"]], "items": [""],
        }, "files": []}})
        facts = {}
        for instant, concepts in ((False, issuer["facts"]), (True, issuer["instant"])):
            for concept, values in concepts.items():
                rows = []
                for (start, end), amount in zip(issuer["dates"], values):
                    rows.append({"end": end, "val": amount * 1_000_000, "accn": acc, "form": form,
                                 **({} if instant else {"start": start})})
                facts[concept] = {"units": {"USD": rows}}
        http(folder, f"{DATA}/api/xbrl/companyfacts/CIK{cik:010}.json",
             data={"facts": {issuer["taxonomy"]: facts}})


def archive_examples(folder):
    if not ARCHIVE.exists():
        return None
    with zipfile.ZipFile(ARCHIVE) as arc:
        original = json.loads(arc.read("report.json"))
        snapshots = [json.loads(arc.read(name)) for name in arc.namelist()
                     if name.startswith("snapshot_") and name.endswith(".json")]
    for record in snapshots:
        payload = record.get("payload") or {}
        evidence = payload.get("evidence", [])
        if record.get("tool") == "get_market_structure":
            yahoo = next((r for r in evidence if r.get("provider") == "yahoo"), None)
            if yahoo:
                bars = yahoo["value"]["bars"]
                put(folder, "ohlcv__PAM__1d", {"index": [bar["start"] for bar in bars],
                    "data": [[bar.get(name) for name in ("open", "high", "low", "close", "volume")] for bar in bars]})
        elif record.get("tool") == "get_event_timeline":
            alpaca = []
            rss = ElementTree.Element("rss")
            channel = ElementTree.SubElement(rss, "channel")
            for row in evidence:
                val = row.get("value") or {}
                if row.get("provider") == "alpaca":
                    alpaca.append({"id": row.get("reference"), "headline": val.get("headline"), "source": val.get("publisher"),
                                   "url": row.get("url"), "created_at": row.get("published"), "updated_at": val.get("updated"),
                                   "summary": val.get("summary"), "symbols": val.get("entities", [])})
                if row.get("provider") == "fed_rss" and row.get("published"):
                    item = ElementTree.SubElement(channel, "item")
                    ElementTree.SubElement(item, "title").text = val.get("headline")
                    ElementTree.SubElement(item, "link").text = row.get("url")
                    ElementTree.SubElement(item, "pubDate").text = format_datetime(datetime.fromisoformat(row["published"]))
            http(folder, ALPACA_NEWS, {"symbols": "PAM", "limit": 20, "include_content": "false"}, data={"news": alpaca})
            http(folder, FED_RSS, text=ElementTree.tostring(rss, encoding="unicode"))
        elif record.get("tool") == "get_news":
            items = (payload.get("data") or {}).get("items", [])
            if items:
                put(folder, "news__PAM", [{"title": row.get("headline"), "publisher": row.get("publisher"),
                    "link": row.get("link"), "pubDate": row.get("date"),
                    "relatedTickers": ["PAM"] if row.get("relevance") == "issuer" else []} for row in items])
    return original["run"]["run_id"]


def main():
    if not (ROOT / "web/dist/index.html").exists():
        raise SystemExit("Build web/dist first.")
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "presentation_diagrams.py")], check=True)
    with tempfile.TemporaryDirectory(prefix="sextant-presentation-", ignore_cleanup_errors=True) as tmp:
        box = Path(tmp)
        for rel in COPY:
            shutil.copytree(ROOT / rel, box / rel, ignore=shutil.ignore_patterns("__pycache__"))
        fixtures = box / "tests" / "fixtures" / "sources"
        sec_examples(fixtures)
        old_run = archive_examples(fixtures)
        db = box / "data" / "review.db"
        db.parent.mkdir()
        if USER_DB.exists() and old_run:
            with sqlite3.connect(USER_DB.resolve().as_uri() + "?mode=ro", uri=True) as source, sqlite3.connect(db) as copy:
                source.backup(copy)
        env = {k: v for k, v in os.environ.items() if not any(s in k for s in ("_API_KEY", "_SECRET", "TOKEN"))}
        env.update(SEXTANT_DB=str(db), SEXTANT_FIXTURES=str(fixtures), SEXTANT_OFFLINE="1", MOCK_SPEED="0",
                   SEXTANT_ANALYSIS_ENABLE="1", SEXTANT_ANALYSIS_GEMINI_SOFT_STOP="1", LOCAL_MODEL="fixture-local",
                   LOCAL_BASE_URL="http://127.0.0.1:1234/v1", SEXTANT_TEST_ANALYSIS_DELAY="1.2",
                   BUDGET_THB="100", USD_THB="33", PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)
        port = free_port()
        url = f"http://127.0.0.1:{port}"
        srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.tests.fake_analysis:app", "--port", str(port),
                                "--log-level", "warning", "--no-proxy-headers"], cwd=box, env=env)
        try:
            if not wait_for_api(url):
                raise RuntimeError("Could not start the isolated browser workspace.")
            return subprocess.run(["node", "e2e/presentation.mjs", url, str(OUT), old_run or ""],
                                  cwd=ROOT / "web", check=False, timeout=240).returncode
        finally:
            stop(srv)


if __name__ == "__main__":
    raise SystemExit(main())
