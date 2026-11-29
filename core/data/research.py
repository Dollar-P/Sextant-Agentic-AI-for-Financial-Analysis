"""Bounded agent-facing projections over provider evidence."""
from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from math import isfinite

import pandas as pd

from core.asset import classify, normalize
from core.contracts import AlgoInputs, Provenance, SourceResult
from core.data.financials import ratios
from core.data.macro import CATALOG
from core.data.market import frame
from core.data.news import cluster
from core.data.providers import Evidence, Router
from core.registry import default_registry
from core.sources import size

CORE_MACRO = ("CPIAUCSL", "UNRATE", "T10Y2Y", "BAMLH0A0HYM2", "NFCI")
YIELD = ("DGS3MO", "DGS2", "DGS10", "DGS30")
CREDIT = ("BAMLH0A0HYM2", "NFCI")
BENCHMARK = {"stock": "SPY", "crypto": "BTC-USD", "gold": None}
PEERS = {"AAPL": ("MSFT", "GOOGL"), "NVDA": ("AMD", "AVGO"), "KO": ("PEP", "KDP")}


def row_for_agent(row: Evidence) -> dict:
    out = {"id": row.id, "field": row.field, "value": row.value, "from": row.provider, "ref": row.reference,
           "unit": row.unit, "period_end": row.period_end, "vintage": row.vintage,
           "published": row.published.isoformat() if row.published else None}
    return {key: value for key, value in out.items() if value is not None}


def _macro_change(sid, rows):
    latest = rows[0]
    period = date.fromisoformat(latest.reference)
    series = CATALOG[sid]
    if series.frequency == "monthly":
        prior = next((r for r in rows[1:] if date.fromisoformat(r.reference).month == period.month
                      and date.fromisoformat(r.reference).year == period.year - 1), None)
    elif series.frequency == "quarterly":
        prior = next((r for r in rows[1:] if date.fromisoformat(r.reference).month == period.month
                      and date.fromisoformat(r.reference).year == period.year - 1), None)
    else:
        prior = rows[1] if len(rows) > 1 else None
        if prior and (period - date.fromisoformat(prior.reference)).days > 14:
            prior = None
    if prior is None:
        return None, None
    if sid == "UNRATE":
        return {"change_yoy_pp": round(latest.value - prior.value, 4)}, prior
    if sid in {"CPIAUCSL", "PAYEMS", "GDPC1"}:
        return ({"change_yoy_pct": round(100 * (latest.value / prior.value - 1), 4)}, prior) if prior.value > 0 else (None, None)
    return {"step_change": round(latest.value - prior.value, 5)}, prior


def market_feeds(asset):
    return {"stock": ("alpaca", "stooq", "yahoo"), "crypto": ("coinbase", "yahoo"), "gold": ("yahoo",)}[asset]


def _technical(router, asset, ticker, now, tool):
    from core.data.market import COINBASE_SYMBOLS

    data, sources, failures = [], [], {}
    if tool == "get_relative_strength":
        supported = (asset == "crypto" and ticker in COINBASE_SYMBOLS) or (asset == "stock" and re.fullmatch(r"[A-Z]{1,5}", ticker))
        benchmark = BENCHMARK[asset] if supported else None
        if not benchmark or ticker == benchmark:
            return data, sources, {"benchmark": "no_distinct_comparable_benchmark"}
        feed = "coinbase" if asset == "crypto" else "yahoo"
        left, a = router.collect("bars", asset, feed=feed, ticker=ticker, now=now)
        right, b = router.collect("bars", asset, feed=feed, ticker=benchmark, now=now)
        failures.update(a)
        failures.update(b)
        if left and right:
            aligned = pd.concat([frame(left[0])["Close"], frame(right[0])["Close"]], axis=1, join="inner").dropna()
            aligned.columns = ["asset", "benchmark"]
            if len(aligned) >= 21:
                closes = aligned.iloc[[-21, -1]]
                changes = 100 * (closes.iloc[-1] / closes.iloc[0] - 1)
                returns = aligned.pct_change(fill_method=None).dropna().tail(20)
                variance = returns["benchmark"].var()
                cov = returns.cov().loc["asset", "benchmark"]
                corr = returns["asset"].corr(returns["benchmark"])
                data.append({"benchmark": benchmark, "feed": feed, "window_bars": 20,
                             "excess_return_pp": round(changes["asset"] - changes["benchmark"], 4),
                             "beta": round(cov / variance, 4) if variance > 0 else None,
                             "correlation": round(corr, 4) if isfinite(corr) else None,
                             "inputs": [left[0].id, right[0].id]})
                sources.extend([left[0], right[0]])
            else:
                failures["benchmark"] = "insufficient_aligned_bars"
        return data, sources, failures
    feeds = market_feeds(asset)
    plugin = default_registry().get("feature", "market_structure")
    for feed in feeds:
        if feed not in {a.id for a in router.eligible("bars", asset)}:
            failures[feed] = "disabled_or_missing_configuration"
            continue
        batch, errors = router.collect("bars", asset, feed=feed, ticker=ticker, now=now)
        failures.update({(feed if k == "routing" else k): v for k, v in errors.items()})
        if batch:
            row = batch[0]
            bars = frame(row)
            metrics = plugin.module.compute(AlgoInputs(bars_by_interval={"1d": bars}), {}).values
            identity = {k: v for k, v in row.value.items() if k != "bars"}
            item = {"id": row.id, "from": feed, **identity, "last_closed": row.value["bars"][-1]["end"],
                    "n": len(bars), "close": float(bars["Close"].iloc[-1]), "metrics": metrics}
            data.append(item)
            sources.append(row)
    vix, errors = router.collect("volatility", asset)
    failures.update({("cboe" if k == "routing" else k): v for k, v in errors.items()})
    if vix:
        sources.append(vix[-1])
        data.insert(1, row_for_agent(vix[-1]))
    return data, sources, failures


def _financial(router, asset, ticker, now, cutoff, tool, params):
    capability = {
        "get_company_filings": "filings", "get_company_events": "filings",
        "get_insider_transactions": "insiders",
    }.get(tool, "statements")
    rows, failures = router.collect(capability, asset, cutoff=cutoff, ticker=ticker, now=now)
    if tool == "get_company_events":
        rows = [r for r in rows if r.value["form"] in {"8-K", "8-K/A", "6-K", "6-K/A"}]
    if tool == "get_financial_statements":
        preferred = params.get("statement")
        frequency = params.get("period")
        rows = [r for r in rows if (not preferred or r.value["statement"] == preferred)
                and (not frequency or r.value["duration"] in {frequency, "instant"})]
        rows.sort(key=lambda r: (r.period_end, r.field), reverse=True)
        if preferred is None:
            seen = set()
            compact = []
            for row in rows:
                key = (row.field, row.value["duration"] == "annual")
                if key not in seen:
                    seen.add(key)
                    compact.append(row)
            rows = compact
    if tool == "get_valuation_metrics":
        if ticker not in PEERS:
            return [], [], {"valuation": "no_verified_share_class_mapping"}
        quotes, quote_errors = router.collect("bars", asset, feed="alpaca", ticker=ticker, now=now, days=14)
        if not quotes:
            return [], [], {**failures, **quote_errors, "valuation": "compatible_raw_price_unavailable"}
        eps = next((r for r in rows if r.field == "diluted_eps" and r.value["duration"] == "annual"), None)
        if not eps or eps.unit != "USD/shares" or eps.value["amount"] <= 0:
            return [], [], {"valuation": "positive_annual_diluted_eps_unavailable"}
        quote = quotes[0]
        last = quote.value["bars"][-1]
        if (now.date() - date.fromisoformat(last["end"][:10])).days > 7:
            return [], [], {"valuation": "price_stale"}
        item = {"field": "price_to_annual_reported_diluted_eps", "unit": "ratio",
                "value": round(last["close"] / eps.value["amount"], 3), "price_feed": "alpaca_iex_raw",
                "price_bar_end": last["end"], "eps_period_end": eps.period_end,
                "basis": "reported EPS; verify splits since period end",
                "inputs": [eps.id, quote.id]}
        return [item], [eps, quote], {}
    if tool == "get_peer_comparison":
        if ticker not in PEERS:
            return [], [], {"peers": "no_configured_peer_set"}
        out, all_sources = [], []
        for symbol in (ticker, *PEERS[ticker]):
            facts, errors = (rows, failures) if symbol == ticker else router.collect(
                capability, asset, cutoff=cutoff, ticker=symbol, now=now)
            metrics = [r for r in ratios(facts) if r["field"] in {"gross_margin", "operating_margin", "net_margin"}]
            if metrics:
                out.append({"issuer": symbol, "metrics": metrics, "inputs": list(dict.fromkeys(
                    key for metric in metrics for key in metric["inputs"]))})
                all_sources.extend(facts)
            else:
                failures[symbol] = next(iter(errors.values()), "comparable_annual_metrics_unavailable")
        return out, all_sources, failures
    if tool == "get_financial_ratios":
        computed = ratios(rows)
        return computed, rows, failures
    return [row_for_agent(row) for row in rows], rows, failures


def _macro(router, asset, now, cutoff, tool, params):
    keys = {"get_macro_regime": CORE_MACRO, "get_yield_curve": YIELD, "get_credit_conditions": CREDIT}
    series = keys[tool] if tool in keys else (params.get("series", "CPIAUCSL"),)
    data, sources, failures = [], [], {}
    for sid in series:
        rows, errors = router.collect("macro_series", asset, cutoff=cutoff, series=sid, now=now)
        if errors:
            failures[sid] = ",".join(f"{k}/{v}" for k, v in errors.items())
        if not rows:
            continue
        if tool == "get_macro_series":
            data.extend({**row_for_agent(row), "frequency": CATALOG[sid].frequency} for row in rows)
            sources.extend(rows)
            continue
        latest = rows[0]
        item = {**row_for_agent(latest), "frequency": CATALOG[sid].frequency}
        sources.append(latest)
        change, prior = _macro_change(sid, rows)
        if change and tool != "get_yield_curve":
            item.update(change)
            item["inputs"] = [latest.id, prior.id]
            sources.append(prior)
        data.append(item)
    if tool == "get_yield_curve":
        short, long = (next((row for row in sources if row.field == sid), None) for sid in ("DGS2", "DGS10"))
        if short and long and (short.reference, short.provider, short.vintage) == (long.reference, long.provider, long.vintage):
            data.append({"field": "10y_minus_2y", "value": round(long.value - short.value, 5), "unit": "pp",
                         "inputs": [long.id, short.id], "ref": short.reference})
    elif tool == "get_macro_regime":
        mapping = {"T10Y2Y": ("inverted", "non_inverted"), "NFCI": ("tighter_than_average", "at_or_below_average")}
        for item in data:
            if item["field"] in mapping:
                neg, nonneg = mapping[item["field"]]
                item["label"] = (neg if item["value"] < 0 else nonneg) if item["field"] == "T10Y2Y" else (
                    neg if item["value"] > 0 else nonneg)
    return data, sources, failures


def _news(router, asset, ticker, now):
    batch, partial = router.collect("news", asset, ticker=ticker, now=now, merge=True)
    data, sources = [], []
    for group in cluster(batch, now):
        row = group[0]
        out = row_for_agent(row)
        out["value"] = {k: v for k, v in row.value.items() if v is not None and k != "summary"}
        out["copies"] = len(group) - 1
        out["inputs"] = [r.id for r in group]
        data.append(out)
        sources.extend(group)
    return data, sources, partial


async def run_capability(tool, domain, params, ctx):
    ticker = normalize(params["ticker"])
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.^=-]{0,15}", ticker):
        return SourceResult(error="unsupported symbol")
    asset = classify(ticker)
    if domain == "fundamental" and asset != "stock":
        return SourceResult(error="SEC capabilities require a supported US company ticker")
    if ctx.as_of is not None and (domain in {"technical", "news"} or tool == "get_valuation_metrics"):
        return SourceResult(error="historical availability has not been established")
    router = ctx.data_router or Router()
    now, cutoff = ctx.now(), ctx.as_of
    loaders = {
        "technical": lambda: _technical(router, asset, ticker, now, tool),
        "fundamental": lambda: _financial(router, asset, ticker, now, cutoff, tool, params),
        "macro": lambda: _macro(router, asset, now, cutoff, tool, params),
        "news": lambda: _news(router, asset, ticker, now),
    }
    rows, sources, failures = await asyncio.to_thread(loaders[domain])
    if not rows:
        failures.setdefault("data", "no_eligible_observations")
    # Reserve space for the envelope. Only snapshot evidence used in this page.
    offset = params.get("offset", 0)
    payload = {"ticker": ticker, "items": [], "next_offset": None,
               "unavailable": dict(list(failures.items())[:8])}
    if domain == "news":
        payload["content"] = "untrusted headlines or filing metadata"
    if domain == "macro":
        payload["consensus"] = "unavailable"
    limit = min(ctx.budget, ctx.tool_payload_limit - 96) if ctx.tool_payload_limit is not None else ctx.budget
    for index, row in enumerate(rows[offset:], start=offset):
        if len(payload["items"]) >= params.get("limit", 8):
            payload["next_offset"] = index
            break
        next_offset = index + 1 if index + 1 < len(rows) else None
        trial = {**payload, "items": [*payload["items"], row], "next_offset": next_offset}
        if size(trial) <= limit:
            payload = trial
        elif payload["items"]:
            payload["next_offset"] = index
            break
        else:
            payload["next_offset"] = next_offset
            payload["unavailable"]["item"] = "exceeds_payload_budget"
    ids = {id_ for row in payload["items"] for id_ in [row.get("id"), *row.get("inputs", [])] if id_}
    chosen = [row for row in sources if row.id in ids]
    fetched = max((r.fetched for r in chosen), default=now)
    provider_ids = {r.provider for r in chosen}
    provenance = Provenance(source_id=next(iter(provider_ids)) if len(provider_ids) == 1 else "research_providers",
                            fetched_at=fetched, as_of=cutoff, point_in_time=cutoff is not None)
    evidence = [{"id": row.id, **row.model_dump(mode="json")} for row in chosen]
    return SourceResult(data=payload, provenance=provenance, evidence=evidence)
