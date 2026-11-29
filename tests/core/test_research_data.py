import asyncio
from datetime import datetime, timezone

import pytest

from core import data, experiments
from core.data.fixture_transport import FixtureTransport
from core.data.macro import BLS
from core.data.news import ALPACA_NEWS, FED_RSS, GDELT, cluster
from core.data.providers import ProviderError, Router
from core.data.sec import DATA, TICKERS
from core.tools import load_snapshots

UTC = timezone.utc
NOW = datetime(2026, 11, 30, tzinfo=UTC)
APPLE = "0000320193-25-000079"
NVIDIA = "0001045810-26-000021"
OLD = "0000320193-25-000078"
CONCEPT = "RevenueFromContractWithCustomerExcludingAssessedTax"


class ResearchFixtures(FixtureTransport):
    def provider_get(self, url, params, headers, timeout):
        self.calls.append(("provider_get", (url, params)))
        if url == TICKERS:
            return "", {"0": {"ticker": "AAPL", "cik_str": 320193}, "1": {"ticker": "NVDA", "cik_str": 1045810}}
        if url.startswith(f"{DATA}/submissions/"):
            apple = "320193" in url
            acc = [APPLE, OLD] if apple else [NVIDIA]
            dates = ["2025-10-31T10:01:26Z", "2025-10-29T16:00:00Z"] if apple else ["2026-02-25T21:30:00Z"]
            return "", {"filings": {"recent": {"accessionNumber": acc, "form": ["10-K"] * len(acc),
                                               "acceptanceDateTime": dates}}}
        if url.startswith(f"{DATA}/api/xbrl/companyfacts/"):
            apple = "320193" in url
            def fact(value, accession, start, end):
                return {"val": value, "accn": accession, "form": "10-K", "start": start, "end": end}
            start, end = ("2024-09-29", "2025-09-27") if apple else ("2025-01-27", "2026-01-25")
            sales = [fact(416_161_000_000 if apple else 215_938_000_000, APPLE if apple else NVIDIA, start, end)]
            sales += [fact(410_000_000_000, OLD, start, end)] if apple else []
            return "", {"facts": {"us-gaap": {
                CONCEPT: {"units": {"USD": sales, "EUR": [fact(1, APPLE, start, end)]}},
                "NetIncomeLoss": {"units": {"USD": [fact(120_067_000_000, NVIDIA, start, end)]}},
            }}}
        if url.startswith(BLS):
            return "", {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"data": [
                {"year": "2026", "period": "M10", "value": "200"},
                {"year": "2025", "period": "M10", "value": "190"},
                {"year": "2025", "period": "M13", "value": "999"},
            ]}]}}
        if url == data.FRED_API:
            assert params["observation_end"] == params["realtime_start"] == params["realtime_end"]
            return "", {"observations": [{"date": "2026-10-01", "value": "160"},
                                         {"date": "2026-12-01", "value": "999"}]}
        if url == ALPACA_NEWS:
            return "", {"news": [{"id": 17, "headline": "NVIDIA quarterly earnings rise", "source": "Newswire",
                                  "url": "https://example.com/article?utm_source=wire", "created_at": "2026-11-25T08:00:00Z",
                                  "symbols": ["NVDA"]}]}
        if url == GDELT:
            return "", {"articles": [{"title": "NVIDIA quarterly earnings rise", "domain": "sponsor.example",
                                      "url": "https://sponsor.example/story", "seendate": "20261125T100000Z"}]}
        if url == FED_RSS:
            return '<rss><channel><item><title>FOMC statement</title><link>https://www.federalreserve.gov/new.htm</link><pubDate>Mon, 23 Nov 2026 16:00:00 GMT</pubDate></item></channel></rss>', None
        if "VIX_History" in url:
            return "DATE,OPEN,HIGH,LOW,CLOSE\n11/25/2026,18,19,17,18.5\n", None
        if "stooq.com" in url:
            return "Date,Open,High,Low,Close,Volume\n2026-11-25,100,103,99,102,200\n", None
        if url.endswith("/bars"):
            assert (params["feed"], params["adjustment"]) == ("iex", "raw")
            return "", {"bars": [{"t": "2026-11-25T05:00:00Z", "o": 100, "h": 103, "l": 99, "c": 102, "v": 20}]}
        raise ConnectionError("fixture unavailable")

    def exchange_bars(self, symbol, interval, since, limit, timeout):
        assert symbol == "BTC/USD" and interval == "1d"
        return [[datetime(2026, 11, day, tzinfo=UTC).timestamp() * 1000, 100, 103, 99, 102, 1]
                for day in (27, 28, 30)]


@pytest.fixture
def research_data(_offline_transport):
    fixture = ResearchFixtures(_offline_transport.folder)
    old = data.set_transport(fixture)
    yield fixture
    data.set_transport(old)


def test_sec_annual_values_and_release_cutoff(research_data):
    router = Router()
    rows, _ = router.collect("statements", "stock", ticker="AAPL", now=NOW)
    assert [(r.value["amount"], r.unit, r.reference) for r in rows] == [(416_161_000_000, "USD", APPLE)]
    rows, _ = router.collect("statements", "stock", ticker="AAPL", now=NOW,
                             cutoff=datetime(2025, 10, 31, 9, tzinfo=UTC))
    assert rows[0].value["amount"] == 410_000_000_000
    assert rows[0].reference == OLD
    rows, _ = router.collect("statements", "crypto", ticker="BTC-USD", now=NOW)
    assert rows == []


def test_macro_vintage_excludes_future_publications(research_data):
    router = Router()
    rows, _ = router.collect("macro_series", "gold", series="CPIAUCSL", now=NOW)
    assert [(r.provider, r.value, r.published) for r in rows] == [("bls", 200, None), ("bls", 190, None)]
    rows, _ = router.collect("macro_series", "gold", series="CPIAUCSL", now=NOW, cutoff=NOW)
    assert len(rows) == 1 and rows[0].provider == "fred"
    assert rows[0].vintage == "2026-11-28"
    assert rows[0].available <= NOW
    assert rows[0].published is None


def test_market_basis_and_completed_bars(research_data):
    router = Router()
    rows, _ = router.collect("bars", "stock", feed="alpaca", ticker="KO", now=NOW)
    assert rows[0].value["adjustment"] == "raw" and rows[0].value["exchange"] == "IEX"
    rows, _ = router.collect("bars", "stock", feed="stooq", ticker="KO", now=NOW)
    assert rows[0].reference == "ko.us" and rows[0].value["adjustment"] == "unknown"
    rows, _ = router.collect("bars", "crypto", feed="coinbase", ticker="BTC-USD", now=NOW)
    assert len(rows[0].value["bars"]) == 2
    assert rows[0].value["currency"] == "USD" and rows[0].value["exchange"] == "Coinbase"
    assert router.collect("bars", "crypto", feed="coinbase", ticker="BTC-USD", now=NOW, cutoff=NOW)[0] == []
    with pytest.raises(ValueError, match="explicit feed"):
        router.collect("bars", "crypto", ticker="BTC-USD", now=NOW)


def test_headlines_sources_and_deduplication(research_data):
    rows, _ = Router().collect("news", "stock", ticker="NVDA", now=NOW, merge=True)
    groups = cluster(rows, NOW)
    wire = next(group for group in groups if group[0].provider == "alpaca")
    assert {r.provider for r in wire} == {"alpaca", "gdelt"}
    assert wire[0].url == "https://example.com/article"
    gdelt = next(r for r in wire if r.provider == "gdelt")
    assert gdelt.published is None and gdelt.value["first_seen"]
    assert any(group[0].provider == "fed_rss" for group in groups)


def test_live_timeout_cooldown_and_cache(monkeypatch, fresh_db):
    class LocalFake(data.Transport):
        name = "live"

    monkeypatch.setattr(data, "_TRANSPORT", LocalFake())
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    router = Router()
    assert all(a.id != "alpaca" for a in router.eligible("bars", "stock"))
    assert "ALPACA_API_KEY" not in str(router.inventory())
    attempts = []

    def load():
        attempts.append(1)
        if len(attempts) == 1:
            raise ProviderError("timeout")
        return {"data": 42}

    assert router.fetch("cboe", {"unit_test": "retry"}, load)["payload"] == {"data": 42}
    assert Router().fetch("cboe", {"unit_test": "retry"}, lambda: pytest.fail("cache missed"))["payload"]
    assert len(attempts) == 2

    def limit():
        raise ProviderError("rate_limited", retry_after=5)

    with pytest.raises(ProviderError, match="rate_limited"):
        router.fetch("cboe", {"unit_test": "limit"}, limit)
    with pytest.raises(ProviderError, match="rate_limited"):
        router.fetch("cboe", {"unit_test": "different"}, lambda: pytest.fail("cooldown bypassed"))
    monkeypatch.setattr("core.data.providers._states", {})


def test_pipeline_shared_evidence_reaches_agent_prompts(research_data, fresh_db, monkeypatch):
    from core.llm.mock import MockBackend
    from core.pipeline import run_pipeline

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr("core.context.datetime", FixedClock)
    original = MockBackend.run
    received = {}

    async def capture(self, **args):
        received[args["agent"]] = (args["user"], [spec.name for spec in args["specs"]])
        return await original(self, **args)

    monkeypatch.setattr(MockBackend, "run", capture)
    monkeypatch.setenv("MOCK_SPEED", "0")
    run = asyncio.run(run_pipeline("swing_default", "NVDA", "1M", provider="mock",
                                   data_profile="multi_source_full", seed=7))
    assert set(run.shared_evidence) == {"technical", "fundamental", "macro", "news"}
    assert all(block.get("items") for block in run.shared_evidence.values()), run.shared_evidence
    assert len(run.ok_reports) == 5
    for agent, domain, tool in (("technical", "technical", "get_market_structure"),
                                ("valuation", "fundamental", "get_financial_ratios"),
                                ("business", "fundamental", "get_financial_statements"),
                                ("macro", "macro", "get_macro_regime"),
                                ("psychology", "news", "get_event_timeline"),
                                ("news_researcher", "news", "get_event_timeline")):
        prompt, specs = received[agent]
        evidence = run.shared_evidence[domain]["items"][0]
        assert tool in specs and (evidence.get("id") or evidence["inputs"][0]) in prompt
    snapshots = load_snapshots(run.run_id)
    persisted = {r["id"]: r["data"] for r in snapshots}
    for block in run.shared_evidence.values():
        evidence = persisted[block["snapshot"]]["evidence"]
        ids = {r["id"] for r in evidence}
        assert all((item.get("id") or item["inputs"][0]) in ids for item in block["items"])
    config = experiments.get(run.experiment_id)["config"]
    assert config["research_data"]["profile"] == "multi_source_full"
    assert config["prompts"]["technical"].startswith("analyst@v4")
