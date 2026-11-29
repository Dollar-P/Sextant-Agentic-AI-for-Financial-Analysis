"""Analyst-facing projections of the existing market feeds and feature plugins."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime
from typing import Literal
from urllib.parse import quote, urlsplit

import pandas as pd
from pydantic import BaseModel, Field

from core import data
from core.asset import classify
from core.contracts import AlgoInputs
from core.registry import default_registry

log = logging.getLogger(__name__)
Category = Literal["technical", "fundamentals", "macro", "news"]
Status = Literal["ok", "partial", "no_data", "unsupported", "unavailable"]


def data_mode() -> Literal["live", "fixture"]:
    return "live" if data.transport().name == "live" else "fixture"


def quote_link(symbol: str, section: str) -> str:
    return f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/{section}"


def finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def missing_data(exc: Exception) -> bool:
    # Shared fetchers already distinguish empty responses from transport exceptions.
    return isinstance(exc, ValueError) and str(exc).startswith(("no price data for ", "no fundamentals for "))


class Source(BaseModel):
    source_id: str
    url: str | None = None
    observed_at: str | None = None
    available_at: str | None = None
    fetched_at: str | None = None
    served_at: str


class Metric(BaseModel):
    id: str
    label: str
    group: str
    value: float | str | None
    unit: str | None = None
    description: str | None = None
    plugin_id: str | None = None
    plugin_version: str | None = None
    change_1m: float | None = None
    change_unit: str | None = None
    quality_note: str | None = None
    signal_label: str | None = None
    source: Source


class Article(BaseModel):
    headline: str
    publisher: str | None = None
    relevance: Literal["issuer", "market_context"] | None = None
    source: Source


class Issue(BaseModel):
    code: str
    message: str
    field: str | None = None


class AssetData(BaseModel):
    symbol: str
    category: Category
    status: Status = "ok"
    data_mode: Literal["live", "fixture"] = Field(default_factory=data_mode)
    data: list[Metric | Article] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)


def technical(symbol: str, served: str, response: AssetData) -> None:
    frame = data.fetch_ohlcv(symbol, "1d", "2y").sort_index().tail(400)
    frame = frame[~frame.index.duplicated(keep="last")]
    inputs = AlgoInputs(bars_by_interval={"1d": frame}, context={"interval": "1d"})
    source = Source(source_id="yfinance", url=quote_link(symbol, "history"),
                    observed_at=frame.index[-1].isoformat(), served_at=served)
    registry = default_registry()
    classifier = registry.get("feature", "signal_labels")
    labels = classifier.module if classifier and classifier.enabled else None
    thresholds = classifier.manifest.default_params() if labels else {}
    last = float(frame["Close"].iloc[-1])
    for plugin_id, group, outputs in (
        ("rsi", "Momentum", {"rsi": "Relative strength index"}),
        ("sma", "Trend", {"sma20": "20-bar moving average", "sma50": "50-bar moving average", "sma200": "200-bar moving average"}),
        ("atr", "Volatility", {"atr14": "Average true range", "atr_pct": "Average true range / close"}),
        ("volume_zscore", "Volume", {"volume_z20": "Volume z-score"}),
    ):
        plugin = registry.get("feature", plugin_id)
        if plugin is None or not plugin.enabled:
            response.issues.append(Issue(code="indicator_unavailable", field=plugin_id, message="Indicator is unavailable."))
            continue
        try:
            values = plugin.module.compute(inputs, plugin.manifest.default_params()).values
        except Exception:
            log.exception("indicator %s failed for %s", plugin_id, symbol)
            response.issues.append(Issue(code="indicator_unavailable", field=plugin_id, message="Indicator could not be calculated."))
            continue
        for name, label in outputs.items():
            value = finite(values.get(name))
            spec = plugin.manifest.outputs[name]
            if value is None:
                response.issues.append(Issue(code="missing_indicator", field=name, message=f"{label} is unavailable for these bars."))
            signal = None
            if labels and value is not None:
                if name == "rsi":
                    signal = labels.label_rsi(value, **thresholds["rsi"])
                elif name == "volume_z20":
                    signal = labels.label_volume(value, **thresholds["volume"])
                elif name == "atr_pct":
                    signal = labels.label_volatility(pd.Series(values["atr_pct_recent"], dtype=float), **thresholds["volatility"])
                elif plugin_id == "sma":
                    signal = "close_" + labels.label_vs(last, value)
            response.data.append(Metric(id=name, label=label, group=group, value=value, unit=spec.unit,
                                        signal_label=signal if signal != "n/a" else None,
                                        description=spec.description, plugin_id=plugin_id,
                                        plugin_version=plugin.manifest.version, source=source))


def fundamentals(symbol: str, served: str, response: AssetData) -> None:
    if classify(symbol) != "stock" or symbol.startswith("^") or "=" in symbol:
        response.status = "unsupported"
        response.issues.append(Issue(code="unsupported_asset", message="Company fundamentals are available for supported equity symbols."))
        return
    payload = data.fetch_fundamentals(symbol)
    source = Source(source_id="yfinance", url=quote_link(symbol, "key-statistics"), served_at=served)
    currency = payload.get("currency")
    for name, label, group, unit in (
        ("name", "Company", "Company", None), ("sector", "Sector", "Company", None), ("industry", "Industry", "Company", None),
        ("market_cap", "Market capitalization", "Valuation", currency), ("pe_trailing", "Trailing P/E", "Valuation", "×"),
        ("pe_forward", "Forward P/E", "Valuation", "×"), ("price_to_book", "Price / book", "Valuation", "×"),
        ("gross_margin", "Gross margin", "Profitability", "%"), ("operating_margin", "Operating margin", "Profitability", "%"),
        ("profit_margin", "Net profit margin", "Profitability", "%"), ("roe", "Return on equity", "Profitability", "%"),
        ("revenue_growth_yoy", "Revenue growth · YoY", "Growth", "%"), ("earnings_growth_yoy", "Earnings growth · YoY", "Growth", "%"),
    ):
        raw = payload.get(name)
        value = raw if group == "Company" and isinstance(raw, str) else finite(raw)
        if unit == "%" and isinstance(value, float):
            value = finite(value * 100)
        if value is None:
            response.issues.append(Issue(code="missing_statistic", field=name, message=f"{label} was not supplied."))
        response.data.append(Metric(id=name, label=label, group=group, value=value, unit=unit, source=source))


def macro(_: str, served: str, response: AssetData) -> None:
    values = data.fetch_macro()
    for name, label, group, unit in (
        ("FEDFUNDS", "Federal funds rate", "Rates and curve", "%"), ("DGS10", "US 10-year Treasury yield", "Rates and curve", "%"),
        ("DFII10", "US 10-year real yield", "Rates and curve", "%"), ("T10Y2Y", "US 10-year / 2-year yield spread", "Rates and curve", "pp"),
        ("CPI_YOY", "US CPI · YoY", "Inflation", "%"), ("DXY", "US Dollar Index", "Market context", "index"),
        ("VIX", "Volatility Index", "Market context", "index"),
    ):
        entry = values.get(name) or {}
        value = finite(entry.get("value"))
        if name in {"DXY", "VIX"}:
            source_id, url = "yfinance", quote_link("DX-Y.NYB" if name == "DXY" else "^VIX", "history")
        else:
            source_id, url = "fred", data.fred_public_url("CPIAUCSL" if name == "CPI_YOY" else name)
        quality_note = None
        if entry.get("status") == "comparison_month_missing":
            quality_note = f"Year-over-year inflation is unavailable. FRED has no observation for the comparison month ({entry['comparison_month'][:7]})."
        if value is None:
            response.issues.append(Issue(code=entry.get("status") or "missing_series", field=name,
                                         message=quality_note or f"{label} is unavailable from the configured source."))
        response.data.append(Metric(id=name, label=label, group=group, value=value, unit=unit,
                                    change_1m=finite(entry.get("chg_1m", entry.get("chg_1m_pct"))),
                                    change_unit=entry.get("chg_1m_unit"), quality_note=quality_note,
                                    source=Source(source_id=source_id, url=url, observed_at=entry.get("date"), served_at=served)))


def _published(value: str) -> str | None:
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        clock = datetime.fromisoformat(value)
        return pd.Timestamp(clock).tz_convert("UTC").isoformat() if clock.tzinfo else None
    except (TypeError, ValueError):
        return None


def news(symbol: str, served: str, response: AssetData) -> None:
    for item in data.fetch_news(symbol, limit=20):
        url = item.get("link") or ""
        url = url if urlsplit(url).scheme in {"https", "http"} and urlsplit(url).netloc else None
        response.data.append(Article(headline=item["headline"], publisher=item.get("publisher"), relevance=item.get("relevance"),
                                     source=Source(source_id="yfinance", url=url, observed_at=_published(item.get("date") or ""),
                                                   served_at=served)))


def project(symbol: str, category: Category) -> AssetData:
    response = AssetData(symbol=symbol, category=category)
    try:
        {"technical": technical, "fundamentals": fundamentals, "macro": macro, "news": news}[category](symbol, data.now_iso(), response)
    except Exception as exc:
        log.warning("%s data unavailable for %s (%s)", category, symbol, type(exc).__name__)
        response.status = "no_data" if missing_data(exc) else "unavailable"
        response.issues.append(Issue(code=response.status, message="No observations are available in this feed."))
        return response
    if response.status == "ok":
        if not any(isinstance(row, Article) or row.value is not None for row in response.data):
            response.status = "no_data"
        elif response.issues:
            response.status = "partial"
    return response
