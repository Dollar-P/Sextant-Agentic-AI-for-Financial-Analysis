"""Deterministic calculations on EDGAR facts with explicit period and fact lineage."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta


def amount(row):
    return row.value["amount"]


def standalone_quarters(rows):
    """Obtain reported quarters and derive quarter flows from a compatible fiscal YTD pair."""
    by_period = defaultdict(dict)
    quarters = {}
    for row in rows:
        value = row.value
        if not value["start"]:
            continue
        basis = (value["start"], value["concept"], row.unit)
        previous = by_period[basis].get(value["duration"])
        if previous is None or row.period_end > previous.period_end:
            by_period[basis][value["duration"]] = row
        if value["duration"] == "quarter":
            quarters[row.period_end] = (date.fromisoformat(value["start"]), amount(row), [row])
    for versions in by_period.values():
        for current, prior in (("ytd_6m", "quarter"), ("ytd_9m", "ytd_6m"), ("annual", "ytd_9m")):
            a, b = versions.get(current), versions.get(prior)
            if not a or not b or a.period_end in quarters:
                continue
            start = date.fromisoformat(b.period_end) + timedelta(days=1)
            if 75 <= (date.fromisoformat(a.period_end) - start).days + 1 <= 110:
                quarters[a.period_end] = (start, amount(a) - amount(b), [a, b])
    return quarters


def _ttm(rows):
    quarters = standalone_quarters(rows)
    candidates = sorted(quarters, reverse=True)[:4]
    if len(candidates) != 4:
        return None
    points = [quarters[end] for end in candidates]
    if any(points[i][0] - timedelta(days=1) != date.fromisoformat(candidates[i + 1]) for i in range(3)):
        return None
    lineage = [row for _, _, group in points for row in group]
    if len({(r.unit, r.value["concept"]) for r in lineage}) != 1:
        return None
    return sum(point[1] for point in points), candidates[0], lineage


def ratios(rows):
    by_field = defaultdict(list)
    for row in rows:
        by_field[row.field].append(row)
    out = []

    def emit(key, value, unit, facts, period=None):
        out.append({"field": key, "value": round(value, 5), "unit": unit,
                    "period_end": period or facts[0].period_end, "inputs": list(dict.fromkeys(r.id for r in facts))})

    def paired(key, left, right, duration, unit="ratio", *, scale=1, subtract=False):
        matches = {(r.period_end, r.value["start"], r.unit, r.value.get("taxonomy")): r for r in by_field[right] if r.value["duration"] == duration}
        for a in by_field[left]:
            b = matches.get((a.period_end, a.value["start"], a.unit, a.value.get("taxonomy")))
            if a.value["duration"] == duration and b and a.unit == b.unit and (subtract or amount(b) > 0):
                value = amount(a) - amount(b) if subtract else scale * amount(a) / amount(b)
                emit(key, value, a.unit if subtract else unit, [a, b])
                return

    paired("gross_margin", "gross_profit", "revenue", "annual", "%", scale=100)
    paired("operating_margin", "operating_income", "revenue", "annual", "%", scale=100)
    paired("net_margin", "net_income", "revenue", "annual", "%", scale=100)
    paired("current_ratio", "current_assets", "current_liabilities", "instant")
    paired("liabilities_to_equity", "liabilities", "equity", "instant")
    paired("cash_ratio", "cash", "current_liabilities", "instant")
    debt = {(r.period_end, r.unit): r for r in by_field["long_term_debt_current"]}
    equity = {(r.period_end, r.unit): r for r in by_field["equity"]}
    for noncurrent in by_field["long_term_debt_noncurrent"]:
        current, book = debt.get((noncurrent.period_end, noncurrent.unit)), equity.get((noncurrent.period_end, noncurrent.unit))
        if current and book and amount(book) > 0:
            emit("reported_long_term_debt_to_equity", (amount(current) + amount(noncurrent)) / amount(book),
                 "ratio", [noncurrent, current, book])
            break
    paired("free_cash_flow_annual", "operating_cash_flow", "capex", "annual", subtract=True)
    for name in ("revenue", "net_income", "operating_cash_flow"):
        annual = [r for r in by_field[name] if r.value["duration"] == "annual"]
        if annual:
            a = annual[0]
            b = next((r for r in annual[1:] if 345 <= (date.fromisoformat(a.period_end) -
                     date.fromisoformat(r.period_end)).days <= 385 and r.value["concept"] == a.value["concept"] and r.unit == a.unit
                      and r.value.get("taxonomy") == a.value.get("taxonomy")), None)
            if b and amount(b) > 0:
                emit(f"{name}_annual_growth", (amount(a) / amount(b) - 1) * 100, "%", [a, b])
        ttm = _ttm(by_field[name])
        if ttm:
            value, period, facts = ttm
            emit(f"{name}_ttm", value, facts[0].unit, facts, period)
    return out
