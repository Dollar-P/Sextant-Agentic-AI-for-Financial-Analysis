"""EDGAR company-submission and US GAAP and IFRS company-fact adapter."""
from __future__ import annotations

import re
from math import isfinite
from datetime import date, datetime, timezone
from urllib.parse import quote
from xml.etree import ElementTree

from core.data.providers import Adapter, Evidence, ProviderError

TICKERS = "https://www.sec.gov/files/company_tickers.json"
DATA = "https://data.sec.gov"
HEADERS = {"User-Agent": "SEC_USER_AGENT"}
REPORTS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A"}
CURRENT = {"8-K", "8-K/A", "6-K", "6-K/A"}
INSIDERS = {"4", "4/A"}
FIELDS = {
    "revenue": ("income", "USD", ("RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                                 "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax")),
    "net_income": ("income", "USD", ("NetIncomeLoss", "ProfitLoss")),
    "operating_income": ("income", "USD", ("OperatingIncomeLoss",)),
    "gross_profit": ("income", "USD", ("GrossProfit",)),
    "diluted_eps": ("income", "USD/shares", ("EarningsPerShareDiluted",)),
    "assets": ("balance", "USD", ("Assets",)),
    "current_assets": ("balance", "USD", ("AssetsCurrent",)),
    "liabilities": ("balance", "USD", ("Liabilities",)),
    "current_liabilities": ("balance", "USD", ("LiabilitiesCurrent",)),
    "equity": ("balance", "USD", ("StockholdersEquity",)),
    "cash": ("balance", "USD", ("CashAndCashEquivalentsAtCarryingValue",)),
    "long_term_debt_current": ("balance", "USD", ("LongTermDebtCurrent",)),
    "long_term_debt_noncurrent": ("balance", "USD", ("LongTermDebtNoncurrent",)),
    "operating_cash_flow": ("cash_flow", "USD", ("NetCashProvidedByUsedInOperatingActivities",)),
    "capex": ("cash_flow", "USD", ("PaymentsToAcquirePropertyPlantAndEquipment",)),
}


IFRS = {
    "revenue": ("Revenue",),
    "net_income": ("ProfitLossAttributableToOwnersOfParent", "ProfitLoss"),
    "operating_income": ("ProfitLossFromOperatingActivities",),
    "gross_profit": ("GrossProfit",),
    "diluted_eps": ("DilutedEarningsLossPerShare",),
    "assets": ("Assets",),
    "current_assets": ("CurrentAssets",),
    "liabilities": ("Liabilities",),
    "current_liabilities": ("CurrentLiabilities",),
    "equity": ("EquityAttributableToOwnersOfParent",),
    "cash": ("CashAndCashEquivalents",),
    "long_term_debt_current": ("CurrentBorrowings",),
    "long_term_debt_noncurrent": ("NoncurrentBorrowings",),
    "operating_cash_flow": ("NetCashFlowsFromUsedInOperatingActivities",),
    "capex": ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",),
}


def parse_aware(value):
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt.astimezone(timezone.utc) if dt.tzinfo else None


def _json(router, url):
    return router.http("sec", url, headers=HEADERS)


def _issuer(router, ticker):
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", ticker):
        raise ProviderError("unmapped_symbol")
    rows = _json(router, TICKERS)["payload"].values()
    ciks = {int(row["cik_str"]) for row in rows if row.get("ticker", "").upper() == ticker and row.get("cik_str")}
    if len(ciks) != 1:
        raise ProviderError("unmapped_symbol")
    return ciks.pop()


def _archive(cik, acc):
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"


def filing_url(cik, acc):
    return f"{_archive(cik, acc)}{acc}-index.htm"


def _index(rows):
    result = {}
    for i, acc in enumerate(rows["accessionNumber"]):
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc):
            continue
        entry = {key: values[i] for key, values in rows.items() if isinstance(values, list) and len(values) > i}
        try:
            entry["accepted"] = parse_aware(entry.get("acceptanceDateTime"))
        except ValueError:
            continue
        result[acc] = entry
    return result


def filings(router, cik, cutoff, *, include_history=False):
    response = _json(router, f"{DATA}/submissions/CIK{cik:010}.json")
    payload = response["payload"]["filings"]
    idx = _index(payload["recent"])
    if include_history and cutoff is not None:
        older = cutoff.date().replace(year=cutoff.year - 3, day=1)
        archives = sorted(payload.get("files", []), key=lambda x: x["filingTo"], reverse=True)
        for archive in archives:
            name = archive["name"]
            if (archive["filingFrom"] <= cutoff.date().isoformat() and archive["filingTo"] >= str(older)
                    and re.fullmatch(r"CIK\d{10}-submissions-\d+\.json", name)):
                for acc, entry in _index(_json(router, f"{DATA}/submissions/{name}")["payload"]).items():
                    idx.setdefault(acc, entry)
    return ({acc: entry for acc, entry in idx.items() if entry["accepted"] is not None and
             (cutoff is None or entry["accepted"] <= cutoff)}, response["fetched"])


def filing_rows(cik, idx, fetched, forms):
    for acc, entry in sorted(idx.items(), key=lambda item: item[1]["accepted"], reverse=True):
        form = entry["form"]
        if form not in forms:
            continue
        parsed_items = re.findall(r"\b\d\.\d\d\b", entry.get("items") or "")
        accepted = entry["accepted"]
        yield Evidence(field="filing", value={"form": form, "items": parsed_items, "issuer_cik": str(cik)}, provider="sec",
                       url=filing_url(cik, acc), reference=acc, period_end=entry.get("reportDate") or None,
                       published=accepted, available=accepted, fetched=fetched)


def select_facts(cik, document, idx, fetched, cutoff):
    namespaces = document.get("facts")
    if not isinstance(namespaces, dict):
        raise ProviderError("invalid_company_facts")
    for field, (statement, domestic_unit, concepts) in FIELDS.items():
        grouped = {}
        for taxonomy, tags in (("us-gaap", concepts), ("ifrs-full", IFRS.get(field, ()))):
            facts = namespaces.get(taxonomy, {})
            for priority, concept in enumerate(tags):
                units = facts.get(concept, {}).get("units", {})
                for unit, rows in units.items():
                    if taxonomy == "us-gaap" and domestic_unit in units and unit != domestic_unit:
                        continue
                    currency_pattern = r"[A-Z]{3}/shares" if domestic_unit.endswith("/shares") else r"[A-Z]{3}"
                    if not re.fullmatch(currency_pattern, unit):
                        continue
                    for row in rows:
                        selected = fact_candidate(row, idx, cutoff, statement)
                        if selected is None:
                            continue
                        start, end, duration, accepted, amount = selected
                        rank = (accepted, -priority)
                        key = (start, end, duration, unit, taxonomy)
                        grouped.setdefault(key, []).append((rank, row["accn"], concept, amount))

        periods = sorted(grouped, key=lambda key: (key[1], key[0] or date.min, key[3], key[4]), reverse=True)
        for start, end, duration, unit, taxonomy in periods:
            candidates = grouped[(start, end, duration, unit, taxonomy)]
            rank, acc, concept, value = max(candidates, key=lambda entry: entry[0])
            if len({entry[-1] for entry in candidates if entry[0] == rank}) != 1:
                continue
            yield Evidence(field=field, value={"amount": value, "statement": statement, "duration": duration,
                                               "start": str(start) if start else None, "concept": concept,
                                               "taxonomy": taxonomy, "form": idx[acc]["form"]},
                           unit=unit, provider="sec", url=filing_url(cik, acc), reference=acc,
                           period_end=str(end), published=rank[0], available=rank[0], fetched=fetched)


def fact_candidate(row, idx, cutoff, statement):
    acc, end, start = row.get("accn"), row.get("end"), row.get("start")
    filing = idx.get(acc)
    if not end or not filing or filing["form"] not in REPORTS or row.get("form") != filing["form"]:
        return None
    accepted = filing["accepted"]
    try:
        end = date.fromisoformat(end)
        start = date.fromisoformat(start) if start else None
    except ValueError:
        return None
    if end > accepted.date() or (cutoff and (accepted > cutoff or end > cutoff.date())):
        return None
    if statement == "balance":
        duration = "instant" if start is None else None
    elif start:
        days = (end - start).days + 1
        duration = next((label for label, lo, hi in (("quarter", 75, 110), ("ytd_6m", 155, 205),
                        ("ytd_9m", 245, 295), ("annual", 345, 385)) if lo <= days <= hi), None)
    else:
        duration = None
    amount = row.get("val")
    if duration is None or type(amount) not in (float, int) or not isfinite(amount):
        return None
    return start, end, duration, accepted, amount


def insider_rows(router, cik, idx, fetched):
    entries = sorted(idx.items(), key=lambda item: item[1]["accepted"], reverse=True)
    for acc, entry in [(key, val) for key, val in entries if val["form"] in INSIDERS][:4]:
        primary = entry.get("primaryDocument", "").rsplit("/", 1)[-1]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.xml", primary):
            continue
        response = router.http("sec", _archive(cik, acc) + quote(primary), headers=HEADERS)
        try:
            root = ElementTree.fromstring(response["payload"])
        except ElementTree.ParseError:
            raise ProviderError("invalid_ownership_document") from None
        for node in root.findall("./nonDerivativeTable/nonDerivativeTransaction"):
            amount = node.findtext("transactionAmounts/transactionShares/value")
            price = node.findtext("transactionAmounts/transactionPricePerShare/value")
            day = node.findtext("transactionDate/value")
            if day is None or date.fromisoformat(day) > entry["accepted"].date():
                continue
            yield Evidence(field="insider_transaction", value={
                "form": entry["form"], "code": node.findtext("transactionCoding/transactionCode"),
                "direction": node.findtext("transactionAmounts/transactionAcquiredDisposedCode/value"),
                "security": node.findtext("securityTitle/value"),
                "owner": root.findtext("reportingOwner/reportingOwnerId/rptOwnerName"),
                "shares": float(amount) if amount not in (None, "") else None,
                "reported_price_per_share": float(price) if price not in (None, "") else None,
            }, reference=acc, provider="sec", url=filing_url(cik, acc), period_end=day,
                published=entry["accepted"], available=entry["accepted"], fetched=response["fetched"])


def load(router, provider, capability, asset, cutoff, *, ticker, **_):
    cik = _issuer(router, ticker)
    idx, fetched = filings(router, cik, cutoff, include_history=capability in {"statements", "filings", "insiders"})
    if capability == "statements":
        response = _json(router, f"{DATA}/api/xbrl/companyfacts/CIK{cik:010}.json")
        return list(select_facts(cik, response["payload"], idx, response["fetched"], cutoff))
    if capability == "insiders":
        return list(insider_rows(router, cik, idx, fetched))
    forms = CURRENT if capability == "news" else REPORTS | CURRENT | INSIDERS
    return list(filing_rows(cik, idx, fetched, forms))[:30]


ADAPTERS = (
    Adapter("sec", "2.0.0", {name: ("stock",) for name in ("statements", "filings", "news", "insiders")},
            ("SEC_USER_AGENT",), ("statements", "filings", "insiders"), load),
)
