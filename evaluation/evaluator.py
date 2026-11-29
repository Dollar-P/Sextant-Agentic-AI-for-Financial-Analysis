"""Forward evaluation: once a run's target time has passed, fetch the actual price and score the primary forecast
and every baseline of that run. Ported from Funny Oracle core/scoreboard.py (`actual_price`, `_actual_from_bars`,
`evaluate_due`); scoring per forecast is new, because Funny Oracle stored one forecast per prediction.

Mock runs are never evaluated (no real model; docs/evaluation_plan.md §5). Legacy runs are evaluated normally,
but stay out of headline statistics (MIGRATION D10).
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Callable

import pandas as pd

from core.store import MissingDatabase, connect

log = logging.getLogger(__name__)
UTC = timezone.utc


def utcnow() -> datetime:
    return datetime.now(UTC)


def _settings():
    from core.config import load_settings

    return load_settings()


def _actual_from_bars(df: pd.DataFrame, target: datetime) -> float | None:
    """Close of the last bar starting at or before `target`, if data extends past target."""
    if df.empty or df.index[-1] < target:
        return None
    before = df[df.index <= target]
    return None if before.empty else float(before["Close"].iloc[-1])


def _daily_wait(age: timedelta, settings) -> str:
    if age < timedelta(days=settings.evaluation.daily_target_wait_days):
        return "calendar_wait"
    if age < timedelta(days=settings.evaluation.daily_data_lag_days):
        return "data_lag_window"
    return "due_unresolved"


def outcome_state(run: dict, tags: list[str], settings, now: datetime) -> str:
    """Describe saved outcome availability without fetching data or inferring why it is missing."""
    if run.get("actual_price") is not None:
        return "evaluated"
    if "mock" in tags or run.get("status") != "done" or run.get("forecaster") is None:
        return "unavailable"
    try:
        target = datetime.fromisoformat(run["target_time"])
        age = now - (target if target.tzinfo else target.replace(tzinfo=UTC))
        interval = settings.horizons[run["mode"]][run["horizon"]].interval
    except (TypeError, ValueError, KeyError):
        return "unavailable"
    if age < timedelta():
        return "before_target"
    return _daily_wait(age, settings) if interval == "1d" else "due_unresolved"


def actual_price(ticker: str, mode: str, horizon: str, target: datetime, now: datetime | None = None) -> float | None:
    """The outcome price (Funny Oracle scoreboard.actual_price; wait rules from settings.yaml evaluation)."""
    import core.data as data

    s = _settings()
    interval = s.horizons[mode][horizon].interval
    now = now or utcnow()
    age = now - target
    if interval == "1d":
        wait = _daily_wait(age, s)
        if wait == "calendar_wait":  # wait until the target day's bar is final
            return None
        df = data.fetch_ohlcv(ticker, "1d", "2y")
        days = df.index.date
        if days[-1] < target.date() and wait == "data_lag_window":
            return None  # data hasn't caught up yet (weekend/holiday tolerance)
        on_or_before = df[days <= target.date()]
        return None if on_or_before.empty else float(on_or_before["Close"].iloc[-1])
    # intraday: yfinance keeps 1m for ~7 days, 5m/15m for ~60 days
    candidates = [(interval, s.tools.default_period.get(interval, "5d"))]
    if interval == "1m":
        candidates.append(("5m", "1mo"))
    for iv, period in candidates:
        if iv == "1m" and age > timedelta(days=6):
            continue
        try:
            df = data.fetch_ohlcv(ticker, iv, period)
        except Exception as e:
            log.warning("evaluation fetch failed %s %s: %s", ticker, iv, e)
            continue
        px = _actual_from_bars(df, target)
        if px is not None:
            return px
    return None


def score(f: dict, actual: float) -> dict:
    """Per-forecast scores. hit = None when P(up) = 0.5 (no call). Pinball in return units."""
    up = 1.0 if actual > f["price_now"] else 0.0
    p = min(1 - 1e-12, max(1e-12, f["prob_up"]))
    ret = actual / f["price_now"] - 1
    pin = {}
    for k, tau in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9)):
        d = ret - (f[k] / f["price_now"] - 1)
        pin[k] = max(tau * d, (tau - 1) * d)
    return {"actual_price": actual,
            "hit": None if f["prob_up"] == 0.5 else int((f["prob_up"] > 0.5) == (up > 0.5)),
            "in_band": int(f["p10"] <= actual <= f["p90"]), "abs_pct_error": abs(f["p50"] - actual) / actual,
            "brier": (f["prob_up"] - up) ** 2, "log_loss": -(up * math.log(p) + (1 - up) * math.log(1 - p)),
            "pinball_json": json.dumps(pin)}


def due_runs(now: datetime | None = None, limit: int = 50) -> list[dict]:
    now = now or utcnow()
    with connect() as conn:
        rows = conn.execute(
            "SELECT r.run_id, r.ticker, r.mode, r.horizon, r.target_time FROM runs r"
            " WHERE r.status = 'done' AND r.target_time <= ?"
            " AND COALESCE(r.tags_json, '[]') NOT LIKE '%\"mock\"%'"
            " AND EXISTS (SELECT 1 FROM forecasts f LEFT JOIN evaluations e ON e.forecast_id = f.id"
            "             WHERE f.run_id = r.run_id AND e.forecast_id IS NULL)"
            " ORDER BY r.target_time LIMIT ?", (now.isoformat(timespec="seconds"), limit)).fetchall()
    return [dict(r) for r in rows]


def evaluate_due(max_runs: int = 50, now: datetime | None = None,
                 price_fn: Callable[..., float | None] | None = None) -> int:
    """Fill evaluations for every forecast of runs whose target time has passed. Returns runs evaluated."""
    now = now or utcnow()
    price_fn = price_fn or actual_price
    n = 0
    for r in due_runs(now, max_runs):
        try:
            px = price_fn(r["ticker"], r["mode"], r["horizon"], datetime.fromisoformat(r["target_time"]))
        except Exception as e:
            log.warning("evaluate %s failed: %s", r["run_id"], e)
            continue
        if px is None:
            continue
        write_evaluations(r["run_id"], px, now)
        n += 1
    return n


def write_evaluations(run_id: str, actual: float, now: datetime | None = None) -> int:
    now = now or utcnow()
    with connect() as conn:
        fcs = conn.execute("SELECT f.* FROM forecasts f LEFT JOIN evaluations e ON e.forecast_id = f.id"
                           " WHERE f.run_id = ? AND e.forecast_id IS NULL", (run_id,)).fetchall()
        for f in fcs:
            s = score(dict(f), actual)
            conn.execute("INSERT INTO evaluations (forecast_id, evaluated_at, actual_price, hit, in_band, abs_pct_error,"
                         " brier, log_loss, pinball_json) VALUES (?,?,?,?,?,?,?,?,?)",
                         (f["id"], now.isoformat(timespec="seconds"), s["actual_price"], s["hit"], s["in_band"],
                          s["abs_pct_error"], s["brier"], s["log_loss"], s["pinball_json"]))
    return len(fcs)


def evaluated_forecasts(experiment_id: int | None = None, include_excluded: bool = False) -> list[dict]:
    """Evaluated forecasts joined with their run (headline runs only unless include_excluded)."""
    from core.store import headline_filter

    q = ("SELECT f.id AS forecast_id, f.run_id, f.forecaster, f.version, f.is_primary, f.price_now, f.p10, f.p50,"
         " f.p90, f.prob_up, f.sigma_per_step, f.steps, r.experiment_id, r.ticker, r.asset_type, r.mode, r.horizon,"
         " r.created_at, r.target_time, r.models_json, r.tags_json, r.degraded_json, e.actual_price, e.brier"
         " FROM forecasts f JOIN runs r ON r.run_id = f.run_id JOIN evaluations e ON e.forecast_id = f.id WHERE 1=1")
    a: list = []
    if not include_excluded:
        q += f" AND {headline_filter('r')}"
    if experiment_id is not None:
        q += " AND r.experiment_id = ?"
        a.append(experiment_id)
    try:
        with connect() as conn:
            return [dict(r) for r in conn.execute(q + " ORDER BY r.created_at, f.id", a).fetchall()]
    except MissingDatabase:
        return []
