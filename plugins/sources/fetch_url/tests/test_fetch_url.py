"""Ported from Funny Oracle tests/test_web_tools.py (fetch_url part; network mocked, assertions unchanged except
server.fetch_url(...) → the source runner), plus extraction of the recorded federalreserve.gov page."""
from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from core.data import web

MAX_TOOL_BYTES = 2048
FIX = Path(__file__).parents[4] / "tests" / "fixtures" / "sources"

ARTICLE = ("<html><head><title>Fed cuts</title></head><body><article><h1>Fed cuts rates</h1>"
           + "<p>The Federal Reserve cut its policy rate by 50 basis points on Wednesday, citing credit conditions.</p>"
           + "".join(f"<p>Paragraph {i}: analysts at bank number {i} revised their outlook for {2026 + i % 3} "
                     f"after the decision, expecting yields to move by {i * 3} basis points over {i} weeks.</p>"
                     for i in range(1, 30))
           + "</article></body></html>")


def test_fetch_url_extracts_and_caps_text(monkeypatch, call):
    monkeypatch.setattr(web, "_download", lambda url: (url, ARTICLE))
    out = call("fetch_url", url="https://news.example.com/fed", max_chars=5000)          # cap stays at 1,500
    d = out["data"]
    assert "as_of" in out and d["site"] == "news.example.com" and d["chars_total"] > 1500
    assert len(d["text"]) <= web.FETCH_MAX_CHARS + 1 and d["text"].endswith("…") and "50 basis points" in d["text"]
    assert len(json.dumps(out, ensure_ascii=False)) <= MAX_TOOL_BYTES + 200


def fake_resolve(mapping):
    def getaddrinfo(host, port, *a, **k):
        ip = mapping[host]
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(fam, socket.SOCK_STREAM, 6, "", (ip, port))]
    return getaddrinfo


@pytest.mark.parametrize("url,ip", [
    ("http://router.lan/admin", "192.168.1.1"), ("http://intranet/x", "10.0.0.5"), ("http://localhost:1234/v1", "127.0.0.1"),
    ("http://metadata/latest", "169.254.169.254"), ("http://v6/x", "::1"),
])
def test_fetch_url_refuses_private_addresses(monkeypatch, call, url, ip):
    host = url.split("/")[2].split(":")[0]
    monkeypatch.setattr(web.socket, "getaddrinfo", fake_resolve({host: ip}))
    out = call("fetch_url", url=url)
    assert out["data"] is None and "private" in out["error"]


def test_fetch_url_refuses_redirect_to_private(monkeypatch, call):
    monkeypatch.setattr(web.socket, "getaddrinfo", fake_resolve({"public.example": "93.184.216.34", "inside": "10.1.1.1"}))

    class Stream:
        status_code = 302
        headers = {"location": "http://inside/secret"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def stream(self, method, url):
            return Stream()

    monkeypatch.setattr(web.httpx, "Client", Client)
    out = call("fetch_url", url="http://public.example/page")
    assert out["data"] is None and "private" in out["error"]


def test_fetch_url_refuses_other_schemes(call):
    assert "http(s)" in call("fetch_url", url="file:///etc/passwd")["error"]
    assert "http(s)" in call("fetch_url", url="ftp://example.com/x")["error"]


def test_recorded_page_extracts(monkeypatch, call):
    doc = json.loads((FIX / "web__page.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(web, "_download", lambda url: (url, doc["payload"]["html"]))
    out = call("fetch_url", url=doc["url"])
    d = out["data"]
    assert d["site"] == "www.federalreserve.gov" and d["text"] and len(d["text"]) <= web.FETCH_MAX_CHARS + 1
    assert out["as_of"]
