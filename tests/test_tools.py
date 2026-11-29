"""core/tools.py: snapshots with provenance for every source call; point-in-time executor.
The point-in-time tests are ported from Funny Oracle tests/pro/test_p7_backtest_llm.py (assertions unchanged)."""
from __future__ import annotations

from datetime import date, datetime, timezone

import anyio
import pytest

from core.tools import PointInTimeExecutor, SourceExecutor, load_snapshots
from tests.synth import synthetic_daily

UTC = timezone.utc
HIST = synthetic_daily("stock", start="2023-01-03", end="2025-06-30", seed=3)


def test_every_successful_call_is_snapshotted_with_provenance(fresh_db):
    ex = SourceExecutor(run_id="s1")
    data, tc = anyio.run(lambda: ex.call("get_price_history", {"ticker": "NVDA"}))
    bad, btc = anyio.run(lambda: ex.call("get_price_history", {"ticker": "ZZZZNOTREAL123"}))
    assert tc.snapshot_id and btc.snapshot_id is None and bad["data"] is None
    (snap,) = load_snapshots("s1")
    assert snap["tool"] == "get_price_history" and snap["source_id"] == "yfinance" and snap["point_in_time"] == 1
    assert "finance.yahoo.com/quote/NVDA" in snap["url"] and snap["as_of"] and snap["fetched_at"]
    assert snap["data"] == data                                         # the exact envelope the LLM saw
    assert [r.name for r in ex.results] == ["get_price_history", "get_price_history"]


def test_unknown_tool_is_an_error_envelope(fresh_db):
    data, tc = anyio.run(lambda: SourceExecutor().call("teleport", {}))
    assert data["data"] is None and "unknown tool" in tc.error


def test_pit_executor_never_returns_a_future_bar():
    as_of = datetime(2024, 9, 10, 21, 1, tzinfo=UTC)                   # 1 min after Tuesday's close
    ex = PointInTimeExecutor("NVDA", "stock", as_of, HIST)
    assert ex.bars().index[-1].date() == date(2024, 9, 10) and (ex.bars().index <= as_of).all()
    early = PointInTimeExecutor("NVDA", "stock", datetime(2024, 9, 10, 19, 0, tzinfo=UTC), HIST)  # EDT close 20:00
    assert early.bars().index[-1].date() == date(2024, 9, 9)          # before the close: today's bar isn't final
    data, tc = anyio.run(lambda: ex.call("get_price_history", {"ticker": "NVDA", "period": "1mo"}))
    assert tc.error is None and data["data"]["summary"]["last_bar"].startswith("2024-09-10")
    assert data["data"]["summary"]["last"] == pytest.approx(float(HIST.loc[:"2024-09-10"]["Close"].iloc[-1]), rel=1e-4)
    ind, _ = anyio.run(lambda: ex.call("get_indicators", {"ticker": "NVDA"}))
    assert ind["data"]["last_bar"].startswith("2024-09-10") and "signals" in ind["data"]


def test_pit_executor_refuses_current_data():
    ex = PointInTimeExecutor("NVDA", "stock", datetime(2024, 9, 10, 22, tzinfo=UTC), HIST)
    assert [s.name for s in anyio.run(ex.list_tools)] == ["get_price_history", "get_indicators"]
    for tool in ("get_fundamentals", "get_news", "get_sentiment", "get_macro", "web_search", "fetch_url"):
        data, tc = anyio.run(lambda: ex.call(tool, {"ticker": "NVDA"}))
        assert data["data"] is None and "not available in backtest mode" in tc.error


def test_pit_anonymised_payload_hides_ticker_and_dates():
    ex = PointInTimeExecutor("NVDA", "stock", datetime(2024, 9, 10, 22, tzinfo=UTC), HIST, anonymize=True)
    data, _ = anyio.run(lambda: ex.call("get_price_history", {"ticker": "NVDA"}))
    text = str(data["data"])
    assert "NVDA" not in text and "2024-09-10" not in text and "Asset A" in text and "day 0" in text
