"""Ported from Funny Oracle tests/test_web_tools.py (web_search part; providers and network mocked, assertions
unchanged except server.web_search(...) → the source runner), plus a parse of the recorded Bing RSS fixture."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.data import web

MAX_TOOL_BYTES = 2048
FIX = Path(__file__).parents[4] / "tests" / "fixtures" / "sources"


def hits(n, prefix="r", snippet="x" * 170):
    return [{"title": f"{prefix} title {i}", "url": f"https://news.example.com/{prefix}/{i}", "source": "Example",
             "date": "2026-11-19T10:00+00:00", "snippet": snippet} for i in range(n)]


@pytest.fixture()
def providers(monkeypatch, fresh_db):
    calls = []

    def make(name, result):
        def fn(q, limit):
            calls.append(name)
            if isinstance(result, Exception):
                raise result
            return result[:limit]
        return name, fn

    def set_(*specs):
        monkeypatch.setattr(web, "PROVIDERS", [make(n, r) for n, r in specs])
        return calls

    return set_


def test_rss_first_with_as_of_and_size_budget(providers, call):
    calls = providers(("bing_news_rss", hits(8)), ("duckduckgo", hits(3, "d")))
    out = call("web_search", query="NVIDIA earnings guidance", limit=8)
    assert "as_of" in out and out["data"]["provider"] == "bing_news_rss" and calls == ["bing_news_rss"]
    assert len(json.dumps(out, separators=(",", ":"), ensure_ascii=False)) <= MAX_TOOL_BYTES
    assert out["data"]["count"] == len(out["data"]["results"]) >= 4
    assert out["data"]["results"][0]["snippet"]                     # earliest results keep their snippet


def test_falls_back_to_duckduckgo(providers, call):
    calls = providers(("bing_news_rss", RuntimeError("blocked")), ("google_news_rss", []), ("duckduckgo", hits(3, "d")))
    out = call("web_search", query="gold real yields", limit=6)
    assert out["data"]["provider"] == "duckduckgo" and calls == ["bing_news_rss", "google_news_rss", "duckduckgo"]


def test_all_providers_down_is_an_error_envelope(providers, call):
    providers(("bing_news_rss", RuntimeError("x")), ("duckduckgo", []))
    out = call("web_search", query="anything")
    assert out["data"] is None and "no search provider" in out["error"] and "as_of" in out


def test_results_are_cached(providers, call):
    calls = providers(("bing_news_rss", hits(3)))
    call("web_search", query="btc etf flows")
    call("web_search", query="BTC ETF flows ")     # same query, different case/whitespace → cache hit
    assert calls == ["bing_news_rss"]


def test_empty_query_rejected(providers, call):
    providers(("bing_news_rss", hits(1)))
    assert "empty query" in call("web_search", query="  ")["error"]


def test_bing_link_is_decoded(monkeypatch):
    rss = b"""<?xml version="1.0"?><rss xmlns:news="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>
      <item><title>NVDA &amp; AI</title>
      <link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fexample.com%2fa%3fb%3d1&amp;c=2</link>
      <description>Revenue &lt;b&gt;doubled&lt;/b&gt;</description><pubDate>Thu, 19 Nov 2026 02:01:00 GMT</pubDate>
      <news:Source>Example News</news:Source></item></channel></rss>"""

    class R:
        content = rss

        def raise_for_status(self):
            pass

    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: R())
    (item,) = web.search_bing_news("nvda", 5)
    assert item == {"title": "NVDA & AI", "url": "https://example.com/a?b=1", "source": "Example News",
                    "date": "2026-11-19T02:01+00:00", "snippet": "Revenue doubled"}


def test_duckduckgo_parsing(monkeypatch):
    page = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fx&amp;rut=1">'
            'Gold <b>rallies</b></a> ... <a class="result__snippet" href="#">Real yields fell</a>')

    class R:
        text = page

        def raise_for_status(self):
            pass

    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: R())
    assert web.search_duckduckgo("gold", 5) == [{"title": "Gold rallies", "url": "https://example.org/x",
                                                 "source": "example.org", "date": None, "snippet": "Real yields fell"}]


def test_recorded_bing_rss_parses(monkeypatch, call):
    doc = json.loads((FIX / "web__bing_news_rss.json").read_text(encoding="utf-8"))

    class R:
        content = doc["payload"]["xml"].encode("utf-8")

        def raise_for_status(self):
            pass

    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: R())
    out = call("web_search", query=doc["request"]["query"], limit=3)
    d = out["data"]
    assert d["provider"] == "bing_news_rss" and 1 <= d["count"] <= 3
    for r in d["results"]:
        assert r["title"] and r["url"].startswith("http") and "bing.com/news/apiclick" not in r["url"]
