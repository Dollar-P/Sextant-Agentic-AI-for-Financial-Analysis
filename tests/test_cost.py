"""Tracked vs estimated-actual cost: Gemini search free tier (first N queries per UTC month).
Ported from Funny Oracle tests/test_cost.py (assertions unchanged; budget settings via env vars). The old
`test_agent_timeout_default_is_60` checked config.py; the 60 s default now lives in pipelines/*.yaml and is checked
in tests/test_pipeline.py."""
from __future__ import annotations

import pytest

from core import cost
from core.cost import BudgetExceeded, BudgetGuard, Usage
from core.store import connect

MODEL = "gemini-3.5-flash-lite"
S = 0.014                  # Gemini search, USD per request (config/models.yaml)
CLAUDE_SEARCH_USD = 0.010


def _row(created_at, model=MODEL, searches=0, run_id="r", tokens_in=0):
    u = Usage(model, input_tokens=tokens_in, search_calls=searches)
    c = cost.cost_usd(u)
    with connect() as conn:
        conn.execute("INSERT INTO llm_usage (run_id, created_at, agent, model, input_tokens, output_tokens,"
                     " thinking_tokens, search_calls, cost_usd) VALUES (?,?,?,?,?,?,?,?,?)",
                     (run_id, created_at, "a", model, tokens_in, 0, 0, searches, c))
    return c


def test_searches_within_free_tier_cost_nothing_actual(fresh_db):
    _row("2026-11-01T00:00:00+00:00", searches=3, tokens_in=1_000_000, run_id="a")
    assert cost.total_spent_usd() == pytest.approx(0.30 + 3 * S)      # tracked: list price
    assert cost.total_actual_usd() == pytest.approx(0.30)             # actual: tokens only
    assert cost.run_cost_actual("a") == pytest.approx(0.30)


def test_free_tier_is_per_month_and_chronological(fresh_db, monkeypatch):
    monkeypatch.setenv("GEMINI_SEARCH_FREE_PER_MONTH", "5")
    _row("2026-10-30T00:00:00+00:00", searches=4, run_id="oct")      # 4 of Oct's 5 free
    _row("2026-11-01T00:00:00+00:00", searches=4, run_id="nov1")     # 4 of Nov's 5 free
    _row("2026-11-02T00:00:00+00:00", searches=3, run_id="nov2")     # 1 free, 2 billable
    _row("2026-11-03T00:00:00+00:00", searches=2, run_id="nov3")     # 0 free
    assert cost.run_cost_actual("oct") == pytest.approx(0)
    assert cost.run_cost_actual("nov1") == pytest.approx(0)
    assert cost.run_cost_actual("nov2") == pytest.approx(2 * S)
    assert cost.run_cost_actual("nov3") == pytest.approx(2 * S)
    assert cost.total_spent_usd() == pytest.approx(13 * S)
    assert cost.total_actual_usd() == pytest.approx(4 * S)


def test_claude_searches_are_never_free(fresh_db):
    _row("2026-11-01T00:00:00+00:00", model="claude-haiku-5-5", searches=2, run_id="c")
    assert cost.total_actual_usd() == pytest.approx(2 * CLAUDE_SEARCH_USD)


def test_spend_summary_shows_both(fresh_db):
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _row(now, searches=2)
    s = cost.spend_summary()
    assert s["tracked_usd"] == pytest.approx(2 * S) and s["estimated_actual_usd"] == pytest.approx(0)
    assert s["gemini_searches_this_month"] == 2
    assert s["gemini_free_searches_left"] == cost.free_searches_per_month() - 2


def test_budget_basis(fresh_db, monkeypatch):
    _row("2026-11-01T00:00:00+00:00", searches=100)                 # tracked $1.40, actual $0
    g = BudgetGuard(budget_thb=1.0 * cost.usd_thb())                 # $1 budget
    monkeypatch.setenv("BUDGET_BASIS", "tracked")
    with pytest.raises(BudgetExceeded):
        g.check_call()
    monkeypatch.setenv("BUDGET_BASIS", "actual")
    g.check_call()                                                   # free tier → still under budget
    assert g.remaining_usd() == pytest.approx(1.0)


def test_budget_estimate_per_model(fresh_db):
    """Ported from Funny Oracle tests/test_events.py::test_budget_estimate_per_model (history now from runs)."""
    g = BudgetGuard()
    ref = 0.20
    assert g.estimate_usd("swing", "gemini-3.5-flash-lite") == pytest.approx(ref)   # cheaper → never below 1×
    p, r = cost.price_for("claude-opus-5-5"), cost.price_for("gemini-3.8-flash")
    assert g.estimate_usd("swing", "claude-opus-5-5") == pytest.approx(ref * (p["in"] + p["out"]) / (r["in"] + r["out"]))
    with connect() as conn:
        for i, (m, c) in enumerate([("gemini-3.5-flash-lite", 0.02), ("gemini-3.8-flash", 0.08)]):
            conn.execute("INSERT INTO runs (run_id,created_at,ticker,asset_type,mode,horizon,target_time,status,"
                         "cost_usd,models_json) VALUES (?,'x','NVDA','stock','swing','1M','x','done',?,?)",
                         (f"e{i}", c, f'{{"analyst": "{m}", "judge": "{m}"}}'))
    assert g.estimate_usd("swing", "gemini-3.5-flash-lite") == pytest.approx(0.02 * 1.25)
    assert g.estimate_usd("swing", "gemini-3.8-flash") == pytest.approx(0.08 * 1.25)
    assert g.estimate_usd("swing") == pytest.approx(0.05 * 1.25)
    assert g.estimate_usd("swing", "mock") == 0.0 and g.check_prediction("swing", "mock") == 0.0
