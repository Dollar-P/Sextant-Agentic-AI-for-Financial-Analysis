"""Record offline fixtures for the source plugins: one live fetch per source (network only, no LLM, no cost).

    python scripts/record_fixtures.py            # writes tests/fixtures/sources/*.json

Each fixture holds only the raw upstream fields Sextant reads, plus {source, url, fetched_at, as_of, request}.
Rules:
- FRED is recorded through the key-free public CSV endpoint, even if FRED_API_KEY is set.
- No auth headers are stored.
- Every file is scanned for key-like strings and refused if one is found.
Re-recording changes test inputs, so commit it on its own.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.pop("FRED_API_KEY", None)          # force the public, key-free FRED CSV endpoint

from core.data import COINGECKO, FNG_URL, FRED_CSV, INFO_KEYS, UA, Transport  # noqa: E402
from core.data.fixture_transport import http_key, ohlcv_name  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "sources"
SECRET = re.compile(r"((api[_-]?key|apikey|access[_-]?token|auth[_-]?token|client[_-]?secret|password)\s*[\"'=:]"
                    r"|authorization\s*[\"':]|bearer\s+[A-Za-z0-9._-]{16}|AIza[0-9A-Za-z_-]{20}|AQ\.[A-Za-z0-9_-]{20}"
                    r"|sk-[A-Za-z0-9]{20}|192\.168\.\d)", re.I)
LIVE = Transport()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(name: str, source: str, url: str, request: dict, payload, as_of: str | None) -> None:
    doc = {"source": source, "url": url, "fetched_at": now(), "as_of": as_of, "request": request, "payload": payload}
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    hit = SECRET.search(text)
    if hit:
        raise SystemExit(f"refusing to write {name}: key-like text at offset {hit.start()} (pattern '{hit.re.pattern[:20]}…')")
    (OUT / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(f"  {name}.json  {len(text) / 1024:.1f} KB  as_of={as_of}")


OHLCV = [("NVDA", "1d", "2y"), ("BTC-USD", "1d", "2y"), ("GC=F", "1d", "2y"), ("BTC-USD", "1wk", "5y"),
         ("BTC-USD", "1h", "3mo"), ("BTC-USD", "1m", "1d"), ("^VIX", "1d", "3mo"), ("DX-Y.NYB", "1d", "3mo")]


def record_ohlcv() -> None:
    for t, iv, period in OHLCV:
        df = LIVE.yf_history(t, period, iv)[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        payload = {"index": [ts.isoformat() for ts in df.index],
                   "data": [[float(f"{x:.8g}") for x in row] for row in df.to_numpy().tolist()]}
        write(ohlcv_name(t, iv), "yfinance", f"https://finance.yahoo.com/quote/{t}/history",
              {"ticker": t, "interval": iv, "period": period}, payload, df.index[-1].isoformat())


def record_info_and_news() -> None:
    info = LIVE.yf_info("NVDA")
    write("info__NVDA", "yfinance", "https://finance.yahoo.com/quote/NVDA/key-statistics", {"ticker": "NVDA"},
          {k: info.get(k) for k in INFO_KEYS if k in info}, now())
    for t in ("NVDA", "BTC-USD", "GC=F"):
        items = []
        for it in (LIVE.yf_news(t) or [])[:6]:
            c = it.get("content", it)
            items.append({"content": {
                "title": c.get("title"), "provider": {"displayName": (c.get("provider") or {}).get("displayName")},
                "canonicalUrl": {"url": (c.get("canonicalUrl") or {}).get("url")}, "pubDate": c.get("pubDate")}})
        dates = [i["content"]["pubDate"] for i in items if i["content"]["pubDate"]]
        write(f"news__{t.replace('=', '_')}", "yfinance", f"https://finance.yahoo.com/quote/{t}/news",
              {"ticker": t}, items, max(dates) if dates else None)


def record_http() -> None:
    for sid in ("FEDFUNDS", "DGS10", "DFII10", "T10Y2Y", "CPIAUCSL"):
        text, _ = LIVE.http_get(FRED_CSV, {"id": sid})
        lines = text.strip().splitlines()
        text = "\n".join([lines[0], *lines[-30:]]) + "\n"          # the fetcher reads the last 30 rows only
        params = {"id": sid}
        write(http_key(FRED_CSV, params), "fred", f"https://fred.stlouisfed.org/series/{sid}",
              {"url": FRED_CSV, "params": params}, {"text": text, "json": None}, lines[-1].split(",")[0])
    params = {"limit": 7}
    _, js = LIVE.http_get(FNG_URL, params)
    rows = [{"value": r["value"], "value_classification": r["value_classification"], "timestamp": r["timestamp"]}
            for r in js["data"]]
    as_of = datetime.fromtimestamp(int(rows[0]["timestamp"]), timezone.utc).isoformat()
    write(http_key(FNG_URL, params), "alternative.me", "https://alternative.me/crypto/fear-and-greed-index/",
          {"url": FNG_URL, "params": params}, {"text": None, "json": {"data": rows}}, as_of)

    cparams = {"localization": "false", "tickers": "false", "community_data": "false", "developer_data": "false",
               "sparkline": "false"}
    _, d = LIVE.http_get(f"{COINGECKO}/coins/bitcoin", cparams)
    md = d["market_data"]
    keep = {"symbol": d.get("symbol"), "market_cap_rank": d.get("market_cap_rank"), "market_data": {
        "current_price": {"usd": md["current_price"]["usd"]}, "market_cap": {"usd": md["market_cap"]["usd"]},
        "total_volume": {"usd": md["total_volume"]["usd"]}, "ath": {"usd": md["ath"]["usd"]},
        "ath_change_percentage": {"usd": md["ath_change_percentage"]["usd"]},
        "ath_date": {"usd": (md.get("ath_date") or {}).get("usd")},
        "price_change_percentage_7d": md.get("price_change_percentage_7d"),
        "price_change_percentage_30d": md.get("price_change_percentage_30d"),
        "circulating_supply": md.get("circulating_supply"), "max_supply": md.get("max_supply"),
        "last_updated": md.get("last_updated")}}
    write(http_key(f"{COINGECKO}/coins/bitcoin", cparams), "coingecko", "https://www.coingecko.com/en/coins/bitcoin",
          {"url": f"{COINGECKO}/coins/bitcoin", "params": cparams}, {"text": None, "json": keep}, md.get("last_updated"))
    _, g = LIVE.http_get(f"{COINGECKO}/global", None)
    gd = g["data"]
    keepg = {"data": {"market_cap_percentage": {k: gd["market_cap_percentage"][k] for k in ("btc", "eth")},
                      "total_market_cap": {"usd": gd["total_market_cap"]["usd"]},
                      "market_cap_change_percentage_24h_usd": gd.get("market_cap_change_percentage_24h_usd"),
                      "updated_at": gd.get("updated_at")}}
    as_of = datetime.fromtimestamp(int(gd["updated_at"]), timezone.utc).isoformat() if gd.get("updated_at") else None
    write(http_key(f"{COINGECKO}/global", None), "coingecko", "https://www.coingecko.com/en/global-charts",
          {"url": f"{COINGECKO}/global", "params": None}, {"text": None, "json": keepg}, as_of)


def record_web() -> None:
    import httpx

    from core.data import web

    q = "NVIDIA earnings guidance"
    url = f"https://www.bing.com/news/search?q={q.replace(' ', '+')}&format=rss"
    r = httpx.get(url, headers=web.UA, timeout=web.TIMEOUT, follow_redirects=True)
    r.raise_for_status()
    # keep the first 3 items, verbatim XML, so the real parser runs on real markup
    body = r.text
    items = re.findall(r"<item>.*?</item>", body, flags=re.S)[:3]
    head = body[: body.find("<item>")] if "<item>" in body else body
    xml = head + "".join(items) + "</channel></rss>"
    dates = re.findall(r"<pubDate>(.*?)</pubDate>", xml)
    write("web__bing_news_rss", "bing_news_rss", url, {"query": q}, {"xml": xml}, dates[0] if dates else None)

    page_url = "https://www.federalreserve.gov/monetarypolicy/openmarket.htm"
    with httpx.Client(headers=web.UA, timeout=web.TIMEOUT, follow_redirects=True) as c:
        p = c.get(page_url)
        p.raise_for_status()
    write("web__page", "federalreserve.gov", page_url, {"url": page_url}, {"html": p.text[:40_000],
          "content_type": p.headers.get("content-type", "text/html")}, now())


STEPS = {"ohlcv": record_ohlcv, "yfinance_info_news": record_info_and_news, "http": record_http, "web": record_web}

if __name__ == "__main__":
    import core.data as _data

    _data.HTTP_TIMEOUT = 60.0                     # FRED's public CSV endpoint can be slow
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:] or list(STEPS)            # e.g. `python scripts/record_fixtures.py http web`
    print(f"recording fixtures (live network, one fetch per source): {only}", flush=True)
    for name in only:
        STEPS[name]()
    print("UA used:", UA["User-Agent"])
