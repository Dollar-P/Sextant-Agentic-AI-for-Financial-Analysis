"""Macro series catalog with current observations and date-granularity ALFRED vintages."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

from core.data import FRED_API, FRED_CSV, fred_public_url
from core.data.providers import Adapter, Evidence, ProviderError

ASSETS = ("stock", "crypto", "gold")
CENTRAL = ZoneInfo("America/Chicago")
BLS = "https://api.bls.gov/publicAPI/v2/timeseries/data/"


@dataclass(frozen=True)
class Series:
    category: str
    unit: str
    frequency: str
    bls: str | None = None


CATALOG = {
    "GDPC1": Series("growth", "billions_chained_2017_USD_SAAR", "quarterly"),
    "CPIAUCSL": Series("inflation", "index_1982_1984_100_SA", "monthly", "CUSR0000SA0"),
    "UNRATE": Series("employment", "percent_SA", "monthly", "LNS14000000"),
    "PAYEMS": Series("employment", "thousands_SA", "monthly", "CES0000000001"),
    "FEDFUNDS": Series("monetary_policy", "percent", "monthly"),
    "DGS3MO": Series("yield_curve", "percent", "daily"),
    "DGS2": Series("yield_curve", "percent", "daily"),
    "DGS10": Series("yield_curve", "percent", "daily"),
    "DGS30": Series("yield_curve", "percent", "daily"),
    "DFII10": Series("real_yields", "percent", "daily"),
    "T10Y2Y": Series("yield_curve", "percentage_points", "daily"),
    "BAMLH0A0HYM2": Series("credit", "percentage_points", "daily"),
    "NFCI": Series("financial_conditions", "index", "weekly"),
    "WALCL": Series("liquidity", "millions_USD", "weekly"),
    "DCOILWTICO": Series("commodities", "USD_per_barrel", "daily"),
    "DTWEXBGS": Series("foreign_exchange", "index_Jan_2006_100", "daily"),
}


def _stl(router, provider, sid, cutoff):
    if provider == "fred_csv":
        response = router.http(provider, FRED_CSV, {"id": sid})
        values = list(csv.reader(io.StringIO(response["payload"])))
        return values[-30:], response["fetched"], None, None
    params = {"series_id": sid, "file_type": "json", "sort_order": "desc", "limit": 30}
    available, vintage = None, None
    if cutoff is not None:
        # FRED vintages carry dates. Use a completed Central calendar day so
        # no same-day publication or revision can leak into an intraday run.
        complete_day = cutoff.astimezone(CENTRAL).date() - timedelta(days=1)
        vintage = str(complete_day)
        available = datetime.combine(complete_day + timedelta(days=1), time.min, CENTRAL)
        params.update(realtime_start=vintage, realtime_end=vintage, observation_end=vintage)
    response = router.http(provider, FRED_API, params, secrets={"api_key": "FRED_API_KEY"})
    rows = [(r["date"], r["value"]) for r in response["payload"]["observations"]]
    return rows, response["fetched"], vintage, available


def _bls(router, series, now):
    year = now.astimezone(CENTRAL).year
    response = router.http("bls", BLS + series, {"startyear": year - 2, "endyear": year})
    doc = response["payload"]
    if doc["status"] != "REQUEST_SUCCEEDED":
        raise ProviderError("request_rejected")
    rows = []
    for row in doc["Results"]["series"][0]["data"]:
        month = int(row["period"][1:])
        if row["period"].startswith("M") and 1 <= month <= 12:
            rows.append((f'{row["year"]}-{month:02}-01', row["value"]))
    return rows, response["fetched"]


def load(router, provider, capability, asset, cutoff, *, series, now, **_):
    item = CATALOG.get(series)
    if item is None:
        raise ProviderError("unsupported_series")
    if provider == "bls" and not item.bls:
        return []
    if provider == "bls":
        rows, fetched = _bls(router, item.bls, now)
        url = f"https://data.bls.gov/timeseries/{item.bls}"
        vintage, available = None, None
    else:
        rows, fetched, vintage, available = _stl(router, provider, series, cutoff)
        url = f"https://alfred.stlouisfed.org/series?seid={series}" if vintage else fred_public_url(series)
    out = []
    for columns in rows:
        if len(columns) != 2:
            continue
        period, amount = columns
        try:
            period_date, value = date.fromisoformat(period), float(amount)
        except ValueError:
            continue
        if not isfinite(value) or period_date > (cutoff or now).date():
            continue
        out.append(Evidence(field=series, value=value, period_end=str(period_date) if item.frequency == "daily" else None,
                            provider=provider, url=url, unit=item.unit, vintage=vintage, fetched=fetched,
                            available=available, reference=str(period_date)))
    return sorted(out, key=lambda r: r.reference, reverse=True)


ADAPTERS = (
    Adapter("fred", "1.0.0", {"macro_series": ASSETS}, ("FRED_API_KEY",), ("macro_series",), load),
    Adapter("fred_csv", "1.0.0", {"macro_series": ASSETS}, load=load),
    Adapter("bls", "1.0.0", {"macro_series": ASSETS}, load=load,
            accepts=lambda params: bool((series := CATALOG.get(params.get("series"))) and series.bls)),
)
