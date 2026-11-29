"""P4 evaluation: evaluator, report (docs/evaluation_plan.md v1), calibration, ablation, legacy import, exclusions.

Ported: Funny Oracle tests/test_orchestrator.py::test_evaluation_and_metrics and ::test_actual_from_bars; the
calibration tests of tests/pro/test_p7_backtest_llm.py (assertions unchanged); test_ablation_variants (adapted to
stored-run dicts)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import anyio
import numpy as np
import pandas as pd
import pytest

from core.llm import LLM
from core.pipeline import run_pipeline
from core.store import connect
from evaluation import ablation
from evaluation import calibration as CAL
from evaluation.evaluator import _actual_from_bars, evaluate_due, evaluated_forecasts, score, write_evaluations
from evaluation.report import build_report, compare, save_report, to_markdown
from tests.fakes import FakeExecutor
from tests.role_fake import RoleFake, synthetic_prices  # noqa: F401  (fixture)

UTC = timezone.utc


def test_outcome_state_uses_calendar_and_data_lag_policy():
    from core.config import load_settings
    from evaluation.evaluator import outcome_state

    settings = load_settings()
    target = datetime(2026, 12, 5, 12, tzinfo=UTC)
    run = {"status": "done", "forecaster": "monte_carlo_gbm", "mode": "swing", "horizon": "1W",
           "target_time": target.isoformat()}
    assert outcome_state(run, ["smoke"], settings, target - timedelta(seconds=1)) == "before_target"
    assert outcome_state(run, [], settings, target) == "calendar_wait"
    within_lag = target + timedelta(days=settings.evaluation.daily_target_wait_days)
    assert outcome_state(run, ["legacy"], settings, within_lag) == "data_lag_window"
    overdue = target + timedelta(days=settings.evaluation.daily_data_lag_days)
    assert outcome_state(run, [], settings, overdue) == "due_unresolved"
    assert outcome_state(run, ["mock"], settings, overdue) == "unavailable"
    assert outcome_state({**run, "actual_price": 123.4}, ["smoke"], settings, overdue) == "evaluated"


def _backdate(run_id, minutes):
    t = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    with connect() as conn:
        conn.execute("UPDATE runs SET target_time = ? WHERE run_id = ?", (t, run_id))


def _scalp_run(**kw):
    return anyio.run(lambda: run_pipeline("scalp_default", "BTC-USD", "15m", llm=LLM("gemini", client=RoleFake()),
                                          executor=FakeExecutor(), seed=7, **kw))


# --- ported from test_orchestrator.py --------------------------------------------------------------------------

def test_evaluation_and_metrics(fresh_db, synthetic_prices):
    runs = [_scalp_run() for _ in range(3)]
    for r in runs:
        _backdate(r.run_id, 5)
    pn = [r.forecasts["monte_carlo_gbm"][0].price_now for r in runs]
    # actual: first two above price_now, last one far below the band
    actuals = iter([pn[0] * 1.001, pn[1] * 1.002, pn[2] * 0.5])
    assert evaluate_due(price_fn=lambda *a, **k: next(actuals)) == 3
    rep = build_report()
    (cell,) = rep["cells"].values()
    m = cell["forecasters"]["monte_carlo_gbm"]
    assert cell["n_runs"] == 3 and cell["label"] == "exploratory — no verdict" and rep["confirmatory"] == {}
    assert m["band_coverage"]["value"] == pytest.approx(2 / 3)
    assert 0 <= (m["hit_rate"]["value"] or 0) <= 1 and cell["vs"]["coin_flip"]["verdict"] is None
    assert set(cell["per_agent"]) == {"technical", "macro", "psychology"}
    assert cell["per_agent"]["technical"]["value"] == pytest.approx(1 / 3)  # technical said down (-0.4); 1 of 3 went down
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0] == 9     # primary + 2 baselines × 3
    assert evaluate_due(price_fn=lambda *a, **k: 1.0) == 0                              # nothing left to evaluate


def test_actual_from_bars():
    idx = pd.date_range("2026-11-19 10:00", periods=5, freq="1min", tz="UTC")
    df = pd.DataFrame({"Close": [1, 2, 3, 4, 5]}, index=idx)
    assert _actual_from_bars(df, idx[2].to_pydatetime()) == 3
    assert _actual_from_bars(df, (idx[-1] + pd.Timedelta(minutes=5)).to_pydatetime()) is None


def test_not_due_and_daily_wait_rule(fresh_db, synthetic_prices, monkeypatch):
    from evaluation.evaluator import actual_price

    r = _scalp_run()                                              # target 15 minutes ahead → not due yet
    assert evaluate_due(price_fn=lambda *a, **k: 1.0) == 0
    target = datetime.now(UTC) - timedelta(hours=12)              # daily target only 12 h old → wait
    assert actual_price("NVDA", "swing", "1M", target) is None
    assert r.run_id


def test_score_by_hand():
    f = {"price_now": 100.0, "p10": 90.0, "p50": 100.0, "p90": 110.0, "prob_up": 0.7}
    s = score(f, 120.0)
    assert s["hit"] == 1 and s["in_band"] == 0 and s["brier"] == pytest.approx(0.09)
    assert s["abs_pct_error"] == pytest.approx(20 / 120)
    assert json.loads(s["pinball_json"]) == pytest.approx({"p10": 0.03, "p50": 0.10, "p90": 0.09})
    assert score({**f, "prob_up": 0.5}, 120.0)["hit"] is None                         # no call


# --- exclusions (review: mock and legacy never count) ---------------------------------------------------------

def test_mock_runs_are_never_evaluated_or_reported(fresh_db):
    m = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", provider="mock", seed=1))
    _backdate(m.run_id, 60 * 24 * 40)
    assert evaluate_due(price_fn=lambda *a, **k: 1.0) == 0                              # not even evaluated
    write_evaluations(m.run_id, 999.0)                                                  # even if it were...
    assert evaluated_forecasts() == []                                                  # ...headline queries drop it
    rep = build_report()
    assert rep["cells"] == {} and rep["n_evaluated_runs"] == 0 and rep["n_excluded_runs"] == 1
    assert CAL.evaluated_rows("swing", "stock") == []


# --- plan v2 rules (docs/evaluation_plan_v2.md) ------------------------------------------------------------------

def _insert(conn, run_id, created, primary_p, baseline_p, actual, price=100.0, exp=1, ticker="NVDA", tags="[]",
            mode="swing", horizon="1M", asset="stock", days=30):
    target = created + timedelta(days=days)
    conn.execute("INSERT OR IGNORE INTO experiments (id, created_at, config_hash, config_json) VALUES (?,?,?,?)",
                 (exp, "x", f"h{exp}", "{}"))
    conn.execute("INSERT INTO runs (run_id, experiment_id, created_at, ticker, asset_type, mode, horizon, target_time,"
                 " status, tags_json, models_json, run_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 (run_id, exp, created.isoformat(), ticker, asset, mode, horizon, target.isoformat(), "done", tags,
                  '{"analyst": "m"}', "{}"))
    for fid, p, primary in (("monte_carlo_gbm", primary_p, 1), ("random_walk", baseline_p, 0)):
        conn.execute("INSERT INTO forecasts (run_id, forecaster, version, is_primary, price_now, p10, p50, p90, prob_up,"
                     " sigma_per_step, steps, step_label) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (run_id, fid, "1", primary, price, price * 0.9, price, price * 1.1, p, 0.01, 21, "1d"))


SCHED = '["scheduled"]'


def _many(n, primary_p, outcome_up=True, start=datetime(2025, 1, 1, tzinfo=UTC), tags=SCHED, **kw):
    with connect() as conn:
        for i in range(n):
            _insert(conn, f"r{i}", start + timedelta(days=31 * i), primary_p, 0.5, 110.0 if outcome_up else 90.0,
                    tags=tags, **kw)
    for i in range(n):
        write_evaluations(f"r{i}", 110.0 if outcome_up else 90.0)


POOLED = "exp1|swing|1M|pooled"


def test_beats_needs_30_scheduled_non_overlapping_and_a_ci_below_zero_at_alpha_over_15(fresh_db):
    _many(40, 0.8)                                   # confident and right every time
    rep = build_report()
    v = rep["confirmatory"][POOLED]
    assert v["n"] == 30 and v["verdict"] == "beats" and v["hi"] < 0 and v["alpha"] == pytest.approx(0.05 / 15)
    assert set(rep["confirmatory"]) == {POOLED}                 # swing: pooled only, never per asset type
    cell = rep["cells"]["exp1|swing|1M|stock"]
    assert cell["label"] == "exploratory — no verdict"
    assert all(c["verdict"] is None for c in cell["vs"].values())   # momentum etc. and coin flip: no verdict


def test_verdict_uses_the_first_30_only(fresh_db):
    """No peeking: forecasts after the first 30 never change the verdict."""
    with connect() as conn:
        for i in range(30):
            _insert(conn, f"a{i}", datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=31 * i), 0.8, 0.5, 110.0, tags=SCHED)
        for i in range(30, 60):                     # 30 later, confidently wrong forecasts
            _insert(conn, f"a{i}", datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=31 * i), 0.8, 0.5, 90.0, tags=SCHED)
    for i in range(60):
        write_evaluations(f"a{i}", 110.0 if i < 30 else 90.0)
    v = build_report()["confirmatory"][POOLED]
    assert v["n"] == 30 and v["verdict"] == "beats"


def test_interim_below_30(fresh_db):
    _many(29, 0.8)
    v = build_report()["confirmatory"][POOLED]
    assert v["n"] == 29 and v["verdict"] == "interim — no verdict" and v["label"] == "interim: 29 of 30"


def test_overlapping_forecasts_are_thinned_before_counting(fresh_db):
    with connect() as conn:                          # 40 daily runs with 30-day horizons → only 2 non-overlapping
        for i in range(40):
            _insert(conn, f"o{i}", datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=i), 0.8, 0.5, 110.0, tags=SCHED)
    for i in range(40):
        write_evaluations(f"o{i}", 110.0)
    v = build_report()["confirmatory"][POOLED]
    assert v["n"] == 2 and v["verdict"] == "interim — no verdict"


def test_pooled_cells_thin_overlap_per_ticker(fresh_db):
    """Same dates on 6 tickers: 6 × 5 non-overlapping months = 30 in the pooled cell (plan v2 §2)."""
    with connect() as conn:
        for t_i, tk in enumerate(["NVDA", "AAPL", "MSFT", "BTC-USD", "ETH-USD", "GC=F"]):
            for m in range(5):
                _insert(conn, f"{tk}{m}", datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=31 * m), 0.8, 0.5, 110.0,
                        ticker=tk, tags=SCHED, asset="crypto" if "USD" in tk else "gold" if tk == "GC=F" else "stock")
    with connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT run_id FROM runs")]
    for rid in ids:
        write_evaluations(rid, 110.0)
    v = build_report()["confirmatory"][POOLED]
    assert v["n"] == 30 and v["verdict"] == "beats"


def test_scalp_has_per_asset_type_confirmatory_cells(fresh_db):
    _many(30, 0.8, mode="scalp", horizon="15m", asset="crypto", ticker="BTC-USD", days=1)
    conf = build_report()["confirmatory"]
    assert set(conf) == {"exp1|scalp|15m|pooled", "exp1|scalp|15m|crypto"}


def test_unscheduled_runs_are_exploratory_only(fresh_db):
    _many(40, 0.8, tags="[]")
    rep = build_report()
    assert rep["confirmatory"] == {} and rep["cells"]["exp1|swing|1M|stock"]["n_runs"] == 40


def test_worse_than_baseline_does_not_beat(fresh_db):
    _many(40, 0.8, outcome_up=False)                 # confident and wrong
    v = build_report()["confirmatory"][POOLED]
    assert v["verdict"] == "does not beat" and v["diff"] > 0


def test_smoke_runs_are_listed_with_no_verdict_and_excluded(fresh_db):
    with connect() as conn:
        _insert(conn, "smk", datetime(2026, 11, 28, tzinfo=UTC), 0.6, 0.5, 110.0, tags='["smoke"]')
        _insert(conn, "smk2", datetime(2026, 11, 28, tzinfo=UTC), 0.6, 0.5, 110.0, tags='["smoke"]', ticker="GC=F")
    write_evaluations("smk", 110.0)
    rep = build_report()
    assert rep["cells"] == {} and rep["confirmatory"] == {} and rep["n_excluded_runs"] == 1
    smoke = {s["run_id"]: s for s in rep["smoke_tests"]}
    assert set(smoke) == {"smk", "smk2"} and all(s["verdict"] is None for s in smoke.values())
    assert smoke["smk"]["status"] == "evaluated" and smoke["smk2"]["status"] == "pending"
    assert smoke["smk"]["forecasts"]["monte_carlo_gbm"]["actual_price"] == 110.0
    md = to_markdown(rep)
    assert "## Smoke tests (no verdict)" in md and "| smk " in md


def test_report_markdown_and_saved_with_plan_and_n_boot(fresh_db):
    _many(31, 0.7)
    rep = build_report()
    md = to_markdown(rep)
    assert "docs/evaluation_plan_v2.md (v2.1)" in md and f"| {POOLED} | 30 |" in md and "Not financial advice" in md
    rid = save_report(rep)
    with connect() as conn:
        saved = json.loads(conn.execute("SELECT result_json FROM reports WHERE id = ?", (rid,)).fetchone()[0])
    assert saved["plan"] == "docs/evaluation_plan_v2.md (v2.1)" and saved["n_boot"] == 1000
    assert "15 confirmatory comparisons" in saved["multiple_comparisons"]


def test_run_tags_are_validated_and_stored(fresh_db):
    from core.store import run_tags

    assert run_tags("gemini", ["smoke"]) == ["smoke"] and run_tags("mock", ["scheduled"]) == ["scheduled", "mock"]
    with pytest.raises(ValueError, match="unknown run tag"):
        run_tags("gemini", ["winner"])
    m = anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", provider="mock", seed=1, tags=["smoke"]))
    with connect() as conn:
        assert json.loads(conn.execute("SELECT tags_json FROM runs WHERE run_id = ?", (m.run_id,)).fetchone()[0]) == \
            ["smoke", "mock"]


def test_run_cap_stops_before_the_next_call(fresh_db, synthetic_prices):
    from core.cost import BudgetExceeded

    with pytest.raises(BudgetExceeded, match="Run cap"):
        anyio.run(lambda: run_pipeline("swing_default", "NVDA", "1M", llm=LLM("gemini", client=RoleFake()),
                                       executor=FakeExecutor(), seed=7, max_run_usd=0.0001, run_id="capped"))
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM runs WHERE run_id = 'capped'").fetchone()[0] == 0


def test_compare_bonferroni_marks_marginal_results():
    # P(up) 0.6 every time, right 28 of 40 times (seeded): beats a coin at α = 0.05, not at α / 20
    hit = np.random.default_rng(1).random(40) < 0.68
    rows = [{"run_id": f"r{i}", "ticker": "X", "created_at": i * 10, "target_time": i * 10 + 5, "price_now": 1.0,
             "actual_price": 2.0 if hit[i] else 0.5, "prob_up": 0.6} for i in range(40)]
    base = [{**r, "prob_up": 0.5} for r in rows]
    assert int(hit.sum()) == 28
    assert compare(rows, base, 500, 30, k=1)["verdict"] == "beats"
    assert compare(rows, base, 500, 30, k=20)["verdict"] == "beats (not significant after Bonferroni)"


# --- calibration (ported, assertions unchanged) -----------------------------------------------------------------

def test_pav_textbook():
    assert list(CAL.pav([1, 3, 2, 4, 3, 5])) == [1, 2.5, 2.5, 3.5, 3.5, 5]
    assert list(CAL.pav([3, 2, 1])) == [2, 2, 2]
    fitted = CAL.pav(np.random.default_rng(0).random(200))
    assert np.all(np.diff(fitted) >= 0)


def test_isotonic_fit_is_monotone_and_corrects_overconfidence():
    rng = np.random.default_rng(1)
    raw = rng.uniform(0.2, 0.8, 2000)
    true_p = 0.5 + (raw - 0.5) * 0.4
    y = (rng.random(2000) < true_p).astype(float)
    c = CAL.fit(raw, y)
    assert c.kind == "isotonic" and c.n == 2000
    grid = np.linspace(0.2, 0.8, 25)
    vals = [c(p) for p in grid]
    assert all(b >= a for a, b in zip(vals, vals[1:]))
    assert c(0.8) == pytest.approx(0.62, abs=0.05) and c(0.2) == pytest.approx(0.38, abs=0.05)


def test_calibrator_below_min_n_is_identity_and_platt_fallback():
    assert CAL.fit([0.6] * 10, [1] * 10).kind == "identity"
    c = CAL.fit([0.3] * 30 + [0.7] * 30, [0] * 20 + [1] * 10 + [0] * 10 + [1] * 20)
    edge = CAL.fit(list(np.linspace(0.3, 0.7, 60)), [0] * 57 + [1] * 3)
    assert edge(0.7) < 0.8
    assert c.kind == "platt" and 0.3 < c(0.3) < 0.4 and 0.6 < c(0.7) < 0.7


def test_walk_forward_never_uses_future_labels():
    t0 = datetime(2025, 1, 1, tzinfo=UTC)
    rng = np.random.default_rng(2)
    rows = [{"created_at": t0 + timedelta(days=i), "target_time": t0 + timedelta(days=i + 30),
             "prob_up": float(rng.uniform(0.3, 0.7)), "up": float(rng.random() < 0.5)} for i in range(200)]
    a = CAL.walk_forward(rows)
    flipped = [dict(r, up=1 - r["up"]) if r["target_time"] >= t0 + timedelta(days=120) else r for r in rows]
    b = CAL.walk_forward(flipped)
    assert a[:121] == b[:121] and a[121:] != b[121:]
    assert a[79] is None and a[81] is not None


def test_calibrator_for_bucket(fresh_db):
    get = CAL.calibrator_for(lambda: datetime(2031, 1, 1, tzinfo=UTC))
    assert get("swing", "stock") == (None, 0)
    with connect() as conn:
        for i in range(60):
            _insert(conn, f"c{i}", datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i), 0.3 + 0.4 * (i % 10) / 10, 0.5,
                    110.0 if i % 3 else 90.0)
    for i in range(60):
        write_evaluations(f"c{i}", 110.0 if i % 3 else 90.0)
    cal_fn, n = get("swing", "stock")
    assert n == 60 and cal_fn is not None and 0 < cal_fn(0.5) < 1


# --- ablation (adapted from test_ablation_variants) -------------------------------------------------------------

def test_ablation_variants():
    run = {"s_raw": 0.3, "s_final": 0.4, "adjustment": 0.1, "weights": {"technical": 0.5, "macro": 0.5},
           "price_now": 100.0, "sigma_per_step": 0.02, "steps": 21, "prob_up": 0.61,
           "reports": [{"agent": "technical", "score": 0.6, "confidence": 0.7}, {"agent": "macro", "score": 0.0,
                                                                                  "confidence": 0.6},
                       {"agent": "valuation", "score": 0.9, "confidence": 0.9, "error": "timeout"}]}
    assert ablation.variant_score(run, "full") == 0.4 and ablation.variant_score(run, "team_no_debate") == 0.3
    assert ablation.variant_score(run, "single:macro") == 0.0 and ablation.variant_score(run, "single:valuation") is None
    assert ablation.variant_score(run, "drop:macro") == pytest.approx(0.6 + 0.1)
    assert ablation.variant_names([run])[:2] == ["full", "team_no_debate"] and "drop:valuation" not in ablation.variant_names([run])
    assert ablation.variant_prob_up(run, "full") == 0.61
    assert ablation.variant_prob_up(run, "single:macro") == pytest.approx(0.5)


# --- legacy import ----------------------------------------------------------------------------------------------

def _old_db(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE predictions (id INTEGER PRIMARY KEY, run_id TEXT, created_at TEXT, ticker TEXT, asset_type"
              " TEXT, mode TEXT, horizon TEXT, target_time TEXT, cost_usd REAL, source TEXT, prediction_json TEXT,"
              " actual_price REAL, evaluated_at TEXT, analyst_model TEXT, judge_model TEXT, cost_actual_usd REAL)")
    for i, (actual, src) in enumerate([(62980.8, "cli"), (None, "web"), (None, "pro")], start=1):
        p = {"s_raw": 0.1, "s_final": 0.15, "confidence": 0.6, "weights": {"technical": 1.0}, "prompt_version": "v1",
             "models": {"analyst": "gemini-3.5-flash-lite", "judge": "gemini-3.5-flash-lite"},
             "reports": [{"agent": "technical", "score": 0.2, "confidence": 0.7, "key_points": [], "error": None}],
             "verdict": {"adjustment": 0.05, "headline": "h"},
             "forecast": {"price_now": 63217.6, "p10": 62000.0, "p50": 63200.0, "p90": 64400.0, "prob_up": 0.47,
                          "sigma_per_step": 0.001, "steps": 15, "step_label": "1m", "fan": {}}}
        c.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (i, f"old{i}", "2026-11-19T15:22:35+00:00", "BTC-USD", "crypto", "scalp", "15m",
                   "2026-11-19T15:37:35+00:00", 0.008, src, json.dumps(p), actual,
                   "2026-11-19T16:00:00+00:00" if actual else None, "gemini-3.5-flash-lite", "gemini-3.5-flash-lite",
                   0.008))
    c.commit()
    c.close()


def test_legacy_import_is_tagged_separate_and_excluded(fresh_db, tmp_path):
    from evaluation.legacy import import_legacy

    old = tmp_path / "oracle.db"
    _old_db(old)
    before = old.read_bytes()
    out = import_legacy(old)
    assert out["imported"] == 3 and out["evaluated"] == 1 and out["pending"] == 2
    assert old.read_bytes() == before                                         # the old DB is never written
    assert import_legacy(old)["imported"] == 0                                # idempotent
    with connect() as conn:
        rows = conn.execute("SELECT run_id, experiment_id, tags_json FROM runs").fetchall()
        exp = conn.execute("SELECT note FROM experiments WHERE id = ?", (rows[0]["experiment_id"],)).fetchone()[0]
    assert {r["experiment_id"] for r in rows} == {out["experiment_id"]} and exp == "legacy-funny-oracle"
    assert all("legacy" in json.loads(r["tags_json"]) for r in rows)
    assert evaluated_forecasts() == [] and len(evaluated_forecasts(include_excluded=True)) == 1
    rep = build_report()
    assert rep["cells"] == {} and rep["n_excluded_runs"] == 1
    # pending legacy runs are evaluated normally once due, and still stay out of headline numbers
    assert evaluate_due(price_fn=lambda *a, **k: 63000.0) == 2
    assert evaluated_forecasts() == [] and len(evaluated_forecasts(include_excluded=True)) == 3
