"""core/calendar.py. Ported from Funny Oracle tests/pro/test_p4_broker.py (calendar tests; assertions unchanged).
`test_decision_after_close_fills_next_session_open` is not ported: it tests the paper broker (out of v1); its
calendar part (bar_open_time / bar_close_time of stock daily bars) is covered below."""
from __future__ import annotations

from datetime import datetime, timezone

from core import calendar as cal

UTC = timezone.utc


def test_calendar_nyse_holidays_weekends_and_dst():
    assert not cal.is_trading_day("stock", "2026-11-26")                     # Thanksgiving
    assert cal.is_trading_day("stock", "2026-11-27")                         # early close
    assert cal.nyse_session("2026-11-27")[1] == datetime(2026, 11, 27, 18, 0, tzinfo=UTC)
    assert not cal.is_trading_day("stock", "2026-11-28")                     # Saturday
    assert cal.is_trading_day("crypto", "2026-11-28")
    assert cal.nyse_session("2026-07-01")[0] == datetime(2026, 7, 1, 13, 30, tzinfo=UTC)   # EDT
    assert cal.nyse_session("2026-12-01")[0] == datetime(2026, 12, 1, 14, 30, tzinfo=UTC)  # EST
    fri_after_close = datetime(2026, 11, 20, 21, 30, tzinfo=UTC)
    assert not cal.is_open("stock", fri_after_close)
    assert cal.next_open("stock", fri_after_close) == datetime(2026, 11, 23, 14, 30, tzinfo=UTC)
    assert cal.next_open("stock", datetime(2026, 11, 25, 22, 0, tzinfo=UTC)) == datetime(2026, 11, 27, 14, 30, tzinfo=UTC)
    assert cal.is_open("crypto", datetime(2026, 11, 28, 3, 0, tzinfo=UTC))


def test_calendar_gold_and_bar_open_times():
    assert not cal.is_open("gold", datetime(2026, 11, 21, 12, 0, tzinfo=UTC))          # Saturday
    assert cal.is_open("gold", datetime(2026, 11, 23, 0, 0, tzinfo=UTC))               # Sunday 19:00 NY
    assert not cal.is_open("gold", datetime(2026, 11, 24, 22, 30, tzinfo=UTC))         # Tue 17:30 NY: daily break
    assert cal.next_open("gold", datetime(2026, 11, 24, 22, 30, tzinfo=UTC)) == datetime(2026, 11, 24, 23, 0, tzinfo=UTC)
    assert cal.next_open("gold", datetime(2026, 11, 21, 12, 0, tzinfo=UTC)) == datetime(2026, 11, 22, 23, 0, tzinfo=UTC)
    stock_bar = datetime(2026, 11, 18, 5, 0, tzinfo=UTC)                               # yfinance daily stamp
    assert cal.bar_open_time("stock", "1d", stock_bar) == datetime(2026, 11, 18, 14, 30, tzinfo=UTC)
    assert cal.bar_close_time("stock", "1d", stock_bar) == datetime(2026, 11, 18, 21, 0, tzinfo=UTC)
    assert cal.bar_open_time("gold", "1d", stock_bar) == datetime(2026, 11, 17, 23, 0, tzinfo=UTC)
    assert cal.bar_open_time("crypto", "1d", datetime(2026, 11, 18, tzinfo=UTC)) == datetime(2026, 11, 18, tzinfo=UTC)
    assert len(cal.sessions("stock", "2026-11-23", "2026-11-29")) == 4               # Thanksgiving week


def test_point_in_time_close_rule_after_monday_close():
    """The calendar part of the old broker test: Monday's daily bar is final only after Monday's close."""
    mon = datetime(2026, 11, 16, 5, 0, tzinfo=UTC)
    assert cal.bar_close_time("stock", "1d", mon) == datetime(2026, 11, 16, 21, 0, tzinfo=UTC)
    tue = datetime(2026, 11, 17, 5, 0, tzinfo=UTC)
    assert cal.bar_open_time("stock", "1d", tue) == datetime(2026, 11, 17, 14, 30, tzinfo=UTC)
    assert cal.bar_close_time("crypto", "1d", datetime(2026, 11, 16, tzinfo=UTC)) == datetime(2026, 11, 17, tzinfo=UTC)
