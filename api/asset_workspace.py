"""Read-only presentation of the normalized evidence already used by the committee."""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta
from threading import BoundedSemaphore, Lock
from time import monotonic

import core.data as data
from api.market_data import data_mode, finite
from core.asset import classify
from core.contracts import AlgoInputs
from core.data.financials import ratios
from core.data.instruments import CONTEXT
from core.data.macro import CATALOG
from core.data.market import frame
from core.data.news import cluster
from core.data.providers import Router, utcnow
from core.data.research import _macro, _technical, market_feeds
from core.registry import default_registry

_cache = OrderedDict()
_lock = Lock()
_slots = BoundedSemaphore(4)
_requests = tuple(Lock() for _ in range(32))


def _rows(rows):
    return [{"id": r.id, **r.model_dump(mode="json")} for r in rows]


def _statuses(rows, errors):
    providers = {r.provider for r in rows}
    return [{"provider": provider,
             "status": errors.get(provider, "ok"),
             "fetched": max((r.fetched.isoformat() for r in rows if r.provider == provider), default=None),
             "items": sum(r.provider == provider for r in rows)}
            for provider in sorted(providers | set(errors))]


def _project(symbol, view, feed, series, router):
    now = utcnow()
    asset = classify(symbol)
    issues = {}
    evidence = []
    result = {"symbol": symbol, "asset": asset, "view": view, "data_mode": data_mode(),
              "served_at": now.isoformat(), "instrument": CONTEXT.get(symbol),
              "market_feeds": market_feeds(asset), "data": {}, "providers": []}
    content = result["data"]

    def take(capability, **kwargs):
        rows, errors = router.collect(capability, asset, ticker=symbol, now=now, **kwargs)
        evidence.extend(rows)
        issues.update(errors)
        return rows

    if view == "overview":
        rows = take("volatility")
        content["conditions"] = _rows(rows[-1:])
        if asset == "stock":
            try:
                info = data.fetch_fundamentals(symbol)
            except Exception:
                issues["yahoo"] = "company_metadata_unavailable"
            else:
                content["company_metadata"] = {key: info[key] for key in ("name", "sector", "industry", "market_cap", "currency")
                                               if info.get(key) is not None}
        if asset == "crypto":
            try:
                content["sentiment"] = data.fetch_fear_greed()
            except Exception:
                issues["alternative_me"] = "sentiment_unavailable"
        content["coverage"] = {cap: [a.id for a in router.eligible(cap, asset)] for cap in
                               ("bars", "statements", "macro_series", "news")}
    elif view == "technical":
        rows = take("bars", feed=feed, days=300)
        if rows:
            row = rows[0]
            bars = frame(row)
            content["feed"] = {k: v for k, v in _rows([row])[0].items() if k != "value"}
            content["identity"] = {k: v for k, v in row.value.items() if k != "bars"}
            content["candles"] = row.value["bars"]
            latest_day = date.fromisoformat(row.value["bars"][-1]["end"][:10])
            content["freshness"] = "stale" if (now.date() - latest_day).days > 7 else "recent"
            content["indicators"] = {}
            inputs = AlgoInputs(bars_by_interval={"1d": bars}, context={"interval": "1d"})
            reg = default_registry()
            for name in ("market_structure", "sma", "ema", "rsi", "macd", "atr", "bollinger"):
                plugin = reg.get("feature", name)
                if plugin is None or not plugin.enabled:
                    continue
                vals = plugin.module.compute(inputs, plugin.manifest.default_params()).values
                for key, val in vals.items():
                    if key in plugin.manifest.outputs and isinstance(val, (int, float)) and data._num(val) is not None:
                        content["indicators"][key] = {"value": val, "unit": plugin.manifest.outputs[key].unit}
            overlays = {}
            for average in ("sma", "ema"):
                p = reg.get("feature", average)
                if p and p.enabled:
                    for period, values in p.module.series(bars["Close"]).items():
                        overlays[f"{average.upper()} {period}"] = [finite(value) for value in values]
            bb = reg.get("feature", "bollinger")
            if bb and bb.enabled:
                bands = bb.module.bollinger(bars["Close"], **bb.manifest.default_params())
                for key in ("upper", "mid", "lower"):
                    overlays[f"Bollinger {key}"] = [finite(value) for value in bands[key]]
            content["overlays"] = overlays
            relative, refs, notices = _technical(router, asset, symbol, now, "get_relative_strength")
            content["benchmark"] = relative
            content["benchmark_sources"] = [{k: v for k, v in ref.model_dump(mode="json").items() if k != "value"} for ref in refs]
            if notices:
                content["benchmark_status"] = notices
    elif view == "fundamentals":
        if asset == "stock":
            statements = take("statements")
            limited = {}
            for row in statements:
                duration = row.value["duration"]
                if duration in {"annual", "quarter", "instant"}:
                    group = limited.setdefault((row.field, duration), [])
                    if len(group) < 8:
                        group.append(row)
            content["statements"] = _rows([row for group in limited.values() for row in group])
            lookup = {r.id: r for r in statements}
            content["ratios"] = [{**item, "sources": _rows([lookup[key] for key in item["inputs"] if key in lookup])}
                                 for item in ratios(statements)]
            content["filings"] = _rows(take("filings")[:12])
            if any(r.value.get("form") in ("4", "4/A") for r in evidence):
                content["insiders"] = _rows(take("insiders")[:12])
        elif asset == "crypto":
            try:
                content["asset_metrics"] = data.fetch_onchain_lite(symbol)
            except Exception:
                issues["coingecko"] = "asset_metrics_unavailable"
        else:
            content["asset_note"] = "Company statements are unavailable for this commodity instrument."
    elif view == "macro":
        series_id = series or ("DFII10" if asset == "gold" else "T10Y2Y")
        content["catalog"] = {key: vars(val) for key, val in CATALOG.items()}
        content["selection"] = series_id
        content["observations"] = _rows(take("macro_series", series=series_id))
        items, refs, errors = _macro(router, asset, now, None, "get_macro_regime", {})
        content["regime"] = items
        evidence.extend(refs)
        issues.update(errors)
        content["context"] = ("US and global rate and dollar context for gold." if asset == "gold"
                              else "US and global conditions. Argentine domestic series are unavailable." if symbol == "PAM"
                              else "US and global market conditions.")
    else:
        rows = take("news", merge=True)
        # Old recordings may predate the requested window. Disclose their reference date.
        dated = [r.published for r in rows if r.published]
        reference = max(dated) if data_mode() == "fixture" and dated else now
        content["as_of"] = reference.isoformat()
        content["events"] = [_rows(group) for group in cluster(rows, reference)[:24]]
    result["providers"] = _statuses(evidence, issues)
    return result


def project_workspace(symbol, view, feed, series, *, refresh=False):
    key = (id(data.transport()), data_mode(), symbol, view, feed, series)
    with _lock:
        cached = _cache.get(key)
        if not refresh and cached and monotonic() < cached[0]:
            return cached[1]
    with _requests[hash(key) % len(_requests)], _slots:
        with _lock:
            cached = _cache.get(key)
            if not refresh and cached and monotonic() < cached[0]:
                return cached[1]
        result = _project(symbol, view, feed, series, Router())
        with _lock:
            _cache[key] = (monotonic() + 90, result)
            _cache.move_to_end(key)
            if len(_cache) > 64:
                _cache.popitem(last=False)
        return result
