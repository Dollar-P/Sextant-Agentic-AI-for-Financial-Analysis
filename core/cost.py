"""Cost tracker & budget guard, ported from Funny Oracle core/cost.py.

- `price_for(model)` → USD per 1M tokens from config/models.yaml (exact id, then prefix; dated entries; fallback)
- `cost_usd(usage)` → USD for one LLM call (thinking billed as output)
- `record(...)` → a row in llm_usage
- `BudgetGuard.check_prediction(mode, model)` / `check_call()` → raise BudgetExceeded before spending

Two figures are kept:
- **tracked**: every search query at list price (llm_usage.cost_usd; conservative);
- **estimated actual**: the first `GEMINI_SEARCH_FREE_PER_MONTH` Gemini search queries of each UTC month are free,
  allocated in call order.
The guard uses tracked unless `BUDGET_BASIS=actual`. Budget values come from .env.

Changes: the llm_usage schema (provider, latency_ms; linked to runs by run_id). The history estimate reads `runs`
and excludes legacy-tagged runs (MIGRATION D10).
"""
from __future__ import annotations

import logging
import json
import os
from statistics import median
from dataclasses import dataclass
from datetime import date, datetime, timezone

from core.store import MissingDatabase, connect

log = logging.getLogger(__name__)


class BudgetExceeded(RuntimeError):
    """Raised instead of calling the API when the budget would be exceeded."""


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    search_calls: int = 0
    cached_input_tokens: int | None = None

    def __add__(self, o: "Usage") -> "Usage":
        return Usage(self.model, self.input_tokens + o.input_tokens, self.output_tokens + o.output_tokens,
                     self.thinking_tokens + o.thinking_tokens, self.search_calls + o.search_calls)


def _env(name: str, default: str) -> str:
    return (os.environ.get(name) or default).strip()


def budget_thb() -> float:
    return float(_env("BUDGET_THB", "100"))


def usd_thb() -> float:
    return float(_env("USD_THB", "33"))


def budget_basis() -> str:
    return _env("BUDGET_BASIS", "tracked").lower()


def free_searches_per_month() -> int:
    return int(_env("GEMINI_SEARCH_FREE_PER_MONTH", "5000"))


def _models():
    from core.llm import settings

    return settings.models()


def price_for(model: str, on: date | None = None) -> dict:
    return _models().price_for(model, on)


def is_free(model: str) -> bool:
    p = price_for(model)
    return p["in"] == 0 and p["out"] == 0 and p["search"] == 0


def cost_usd(u: Usage, on: date | None = None) -> float:
    p = price_for(u.model, on)
    return (
        u.input_tokens * p["in"] / 1e6
        + (u.output_tokens + u.thinking_tokens) * p["out"] / 1e6
        + u.search_calls * p["search"]
    )


def record(u: Usage, agent: str, run_id: str | None = None, provider: str | None = None,
           latency_ms: float | None = None, telemetry: dict | None = None) -> float:
    c = cost_usd(u)
    with connect() as conn:
        conn.execute(
            "INSERT INTO llm_usage (run_id, created_at, agent, provider, model, input_tokens, output_tokens,"
            " thinking_tokens, search_calls, cost_usd, latency_ms, telemetry_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, datetime.now(timezone.utc).isoformat(timespec="seconds"), agent, provider, u.model,
             u.input_tokens, u.output_tokens, u.thinking_tokens, u.search_calls, c, latency_ms,
             json.dumps({**telemetry, "cached_input_tokens": u.cached_input_tokens}) if telemetry is not None else None),
        )
    return c


def observed_cost(mode: str, models: dict[str, str], pipeline: str | None = None) -> dict:
    """Descriptive tracked costs for comparable completed runs, independent of admission."""
    sql = ("SELECT cost_usd FROM runs WHERE status='done' AND mode=? AND cost_usd IS NOT NULL"
           " AND json_extract(models_json, '$.analyst')=?"
           " AND COALESCE(tags_json, '[]') NOT LIKE '%\"legacy\"%'"
           " AND COALESCE(tags_json, '[]') NOT LIKE '%\"mock\"%'")
    args = [mode, models["analyst"]]
    if models.get("judge"):
        sql += " AND json_extract(models_json, '$.judge')=?"
        args.append(models["judge"])
    if pipeline is not None:
        sql += " AND pipeline_id=?"
        args.append(pipeline)
    try:
        with connect(readonly=True) as conn:
            costs = [r[0] for r in conn.execute(sql + " ORDER BY id DESC LIMIT 10", args)]
    except MissingDatabase:
        costs = []
    return {"sample_count": len(costs), "median_tracked_usd": median(costs) if costs else None}


def run_cost(run_id: str) -> float:
    with connect() as conn:
        row = conn.execute("SELECT COALESCE(SUM(cost_usd),0) FROM llm_usage WHERE run_id = ?", (run_id,)).fetchone()
    return float(row[0])


def total_spent_usd() -> float:
    with connect() as conn:
        return float(conn.execute("SELECT COALESCE(SUM(cost_usd),0) FROM llm_usage").fetchone()[0])


def _is_gemini(model: str) -> bool:
    return (model or "").removeprefix("models/").startswith("gemini")


def _actual_rows() -> list[tuple[int, str | None, float, float, int, int]]:
    """Every llm_usage row as (id, run_id, tracked_usd, actual_usd, search_calls, free_searches).
    Free searches are allocated chronologically within each UTC month across all Gemini models."""
    with connect() as conn:
        rows = conn.execute("SELECT id, run_id, created_at, model, search_calls, cost_usd FROM llm_usage"
                            " ORDER BY created_at, id").fetchall()
    free_n = free_searches_per_month()
    used: dict[str, int] = {}
    out = []
    for r in rows:
        tracked = float(r["cost_usd"] or 0)
        n = int(r["search_calls"] or 0)
        free = 0
        if n and _is_gemini(r["model"]):
            month = (r["created_at"] or "")[:7]
            left = max(0, free_n - used.get(month, 0))
            free = min(n, left)
            used[month] = used.get(month, 0) + n
        on = None
        try:
            on = datetime.fromisoformat(r["created_at"]).date()
        except (TypeError, ValueError):
            pass
        actual = max(0.0, tracked - free * price_for(r["model"] or "", on)["search"]) if free else tracked
        out.append((int(r["id"]), r["run_id"], tracked, actual, n, free))
    return out


def total_actual_usd() -> float:
    return sum(r[3] for r in _actual_rows())


def run_cost_actual(run_id: str) -> float:
    return sum(r[3] for r in _actual_rows() if r[1] == run_id)


def spent_usd(basis: str | None = None) -> float:
    """Spend on the configured budget basis (tracked | actual)."""
    return total_actual_usd() if (basis or budget_basis()) == "actual" else total_spent_usd()


def searches_this_month(now: datetime | None = None) -> int:
    month = (now or datetime.now(timezone.utc)).strftime("%Y-%m")
    with connect() as conn:
        rows = conn.execute("SELECT model, COALESCE(SUM(search_calls),0) s FROM llm_usage"
                            " WHERE substr(created_at,1,7) = ? GROUP BY model", (month,)).fetchall()
    return sum(int(r["s"]) for r in rows if _is_gemini(r["model"]))


def usd_to_thb(usd: float) -> float:
    return usd * usd_thb()


from core.store import headline_filter  # noqa: E402

NOT_LEGACY = headline_filter()   # excludes mock and legacy runs (name kept for readers of Funny Oracle code)


def spend_summary() -> dict:
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT model, COUNT(*) n, SUM(input_tokens) i, SUM(output_tokens) o, SUM(thinking_tokens) t,"
                " SUM(search_calls) s, SUM(cost_usd) c FROM llm_usage GROUP BY model"
            ).fetchall()
            n_runs = conn.execute(f"SELECT mode, COUNT(*), AVG(cost_usd) FROM runs WHERE {NOT_LEGACY} GROUP BY mode"
                                  ).fetchall()
        actual = total_actual_usd()
        month_searches = searches_this_month()
    except MissingDatabase:
        rows, n_runs, actual, month_searches = [], [], 0.0, 0
    spent = sum(r["c"] or 0 for r in rows)
    return {
        "spent_usd": spent, "spent_thb": usd_to_thb(spent), "tracked_usd": spent, "tracked_thb": usd_to_thb(spent),
        "estimated_actual_usd": actual, "estimated_actual_thb": usd_to_thb(actual), "budget_basis": budget_basis(),
        "gemini_searches_this_month": month_searches,
        "gemini_free_searches_left": max(0, free_searches_per_month() - month_searches),
        "budget_thb": budget_thb(), "by_model": [dict(r) for r in rows],
        "runs": {r[0]: {"count": r[1], "avg_cost_usd": r[2]} for r in n_runs},
    }


class BudgetGuard:
    def __init__(self, budget_thb: float | None = None, run_cap_usd: float | None = None, basis: str | None = None):
        self.budget_thb = globals()["budget_thb"]() if budget_thb is None else budget_thb
        self.run_cap_usd = run_cap_usd      # per-run ceiling: no further call once the run has spent this much
        self.run_id: str | None = None
        self.basis = basis

    @property
    def budget_usd(self) -> float:
        return self.budget_thb / usd_thb()

    def estimate_usd(self, mode: str, model: str | None = None) -> float:
        """Observed average of the last 10 runs × 1.25, else a default.

        With `model`: history of that analyst model only; without history, the mode default scaled by the model's
        token price relative to `reference_price_model` (never below 1×). Without `model`: history of the mode.
        """
        q = (f"SELECT AVG(cost_usd), COUNT(*) FROM (SELECT cost_usd FROM runs WHERE {NOT_LEGACY}"
             " AND mode = ? AND cost_usd > 0"
             + (" AND json_extract(models_json, '$.analyst') = ?" if model else "") + " ORDER BY id DESC LIMIT 10)")
        try:
            with connect() as conn:
                row = conn.execute(q, (mode, model) if model else (mode,)).fetchone()
        except MissingDatabase:
            row = None
        if row and row[1]:
            return max(float(row[0]) * 1.25, 0.001)
        m = _models()
        base = m.default_estimate_usd.get(mode, 0.2)  # type: ignore[call-overload]
        if model and is_free(model):
            return 0.0
        if model:
            p, ref = price_for(model), price_for(m.reference_price_model)
            base *= max(1.0, (p["in"] + p["out"]) / (ref["in"] + ref["out"]))
        return base

    def remaining_usd(self) -> float:
        return self.budget_usd - spent_usd(self.basis)

    def check_prediction(self, mode: str, model: str | None = None) -> float:
        if model and is_free(model):  # local / mock models cost nothing, so they also work when the budget is out
            return 0.0
        spent = spent_usd(self.basis)
        est = self.estimate_usd(mode, model)
        if spent + est > self.budget_usd:
            raise BudgetExceeded(
                f"Budget guard: spent ฿{usd_to_thb(spent):.2f} + estimated ฿{usd_to_thb(est):.2f} for this "
                f"{mode} run would exceed the ฿{self.budget_thb:.0f} budget. Raise BUDGET_THB in .env "
                f"or run in mock mode instead."
            )
        return est

    def check_call(self) -> None:
        if self.run_cap_usd is not None and self.run_id:
            run_spent = run_cost(self.run_id)
            if run_spent >= self.run_cap_usd:
                raise BudgetExceeded(f"Run cap: this run has spent ${run_spent:.4f}, its cap is "
                                     f"${self.run_cap_usd:.4f}; stopping before the next call.")
        spent = spent_usd(self.basis)
        if spent >= self.budget_usd:
            raise BudgetExceeded(f"Budget guard: ฿{usd_to_thb(spent):.2f} spent, budget ฿{self.budget_thb:.0f} reached.")

