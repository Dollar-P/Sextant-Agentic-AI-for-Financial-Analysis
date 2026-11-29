"""Headline and disclosure evidence. External content stays quoted and bounded."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree

from core.asset import CURATED
from core.data import fetch_news
from core.data.providers import Adapter, Evidence, ProviderError

ASSETS = ("stock", "crypto", "gold")
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"
ALPACA_NEWS = "https://data.alpaca.markets/v1beta1/news"
FED_RSS = "https://www.federalreserve.gov/feeds/press_all.xml"
NAMES = {**dict(CURATED), "BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "GC=F": "gold"}
CATEGORIES = {
    "earnings": r"\b(earnings|quarterly results|financial results)\b",
    "guidance": r"\b(guidance|outlook|raises forecast|cuts forecast)\b",
    "regulatory": r"\b(regulator\w*|antitrust|lawsuit|settlement|investigation)\b",
    "merger_acquisition": r"\b(merger|acquisition|acquire[sd]?|takeover)\b",
    "management": r"\b(appoints|resigns|steps down|ceo|cfo)\b",
    "supply_chain": r"\b(supply chain|shipment\w*|supplier\w*|production halt)\b",
    "macro_release": r"\b(fomc|inflation data|jobs report|fed rate|cpi)\b",
}
SEC_ITEMS = {"1.01": "material_agreement", "1.02": "agreement_termination", "2.01": "merger_acquisition",
             "2.02": "earnings", "2.05": "restructuring", "3.01": "listing", "4.02": "non_reliance",
             "5.02": "management", "8.01": "other_material_event"}


def canonical_url(url):
    if not isinstance(url, str):
        return None
    try:
        p = urlsplit(url)
        if p.scheme not in {"https", "http"} or not p.hostname or p.username or p.password or p.port not in {None, 80, 443}:
            return None
        query = [(k, v) for k, v in parse_qsl(p.query) if k in {"id", "articleId", "p"}]
        path = p.path.rstrip("/") or "/"
        clean = urlunsplit((p.scheme, p.hostname.lower(), path, urlencode(sorted(query)), ""))
        return clean if len(clean) <= 380 else None
    except ValueError:
        return None


def clean_text(value, limit):
    plain = re.sub(r"<[^>]*>", " ", unescape(value or ""))
    if re.search(r"[\u00c3\u00c2][\x80-\xbf]", plain):
        try:
            plain = plain.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    plain = unicodedata.normalize("NFC", plain)
    plain = "".join(" " if unicodedata.category(c).startswith("C") else c for c in plain)
    return " ".join(plain.split())[:limit]


def timestamp(value, now):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo and dt <= now else None


def article(provider, fetched, now, *, ticker, headline, publisher=None, url=None, article_id=None,
            published=None, updated=None, first_seen=None, summary=None, relevant=False):
    title, link = clean_text(headline, 180), canonical_url(url)
    if not title or not link:
        return None
    # A future or malformed publication value must never be turned into an undated item.
    pub = timestamp(published, now)
    if published and pub is None:
        return None
    tags = [key for key, pattern in CATEGORIES.items() if re.search(pattern, title, re.I)]
    data = {"headline": title, "publisher": clean_text(publisher, 70) or None,
            "updated": updated if timestamp(updated, now) else None,
            "first_seen": first_seen if timestamp(first_seen, now) else None,
            "summary": clean_text(summary, 260) or None, "entities": [ticker] if relevant else [],
            "categories": tags, "content": "metadata_only", "relevance": "issuer" if relevant else "context"}
    return Evidence(field="headline", value=data, provider=provider, url=link, reference=str(article_id or link),
                    published=pub, fetched=fetched)


def yahoo_news(router, provider, capability, asset, cutoff, *, ticker, now, **_):
    try:
        items = fetch_news(ticker, limit=15)
    except Exception:
        raise ProviderError("upstream") from None
    out = [article(provider, now, now, ticker=ticker, headline=n["headline"], publisher=n.get("publisher"),
                   url=n.get("link"), published=n.get("date"), relevant=n["relevance"] == "issuer")
           for n in items]
    return [row for row in out if row is not None]


def alpaca_news(router, provider, capability, asset, cutoff, *, ticker, now, **_):
    symbol = ticker.replace("-", "") if asset == "crypto" else ticker
    if not re.fullmatch("[A-Z0-9.]{1,12}", symbol):
        raise ProviderError("unmapped_symbol")
    response = router.http(provider, ALPACA_NEWS, {"symbols": symbol, "limit": 20, "include_content": "false"},
                           headers={"APCA-API-KEY-ID": "ALPACA_API_KEY",
                                    "APCA-API-SECRET-KEY": "ALPACA_SECRET_KEY"})
    out = [article(provider, response["fetched"], now, ticker=ticker, headline=n["headline"],
                   publisher=n.get("source"), url=n.get("url"), article_id=n.get("id"),
                   published=n.get("created_at"), updated=n.get("updated_at"), summary=n.get("summary"),
                   relevant=symbol in (n.get("symbols") or ())) for n in response["payload"].get("news", [])]
    return [row for row in out if row is not None]


def gdelt_news(router, provider, capability, asset, cutoff, *, ticker, now, **_):
    name = NAMES.get(ticker)
    if not name:
        raise ProviderError("unmapped_entity")
    response = router.http(provider, GDELT, {"query": f'"{name}" sourcelang:english', "mode": "artlist",
                                           "format": "json", "maxrecords": 20, "timespan": "7d", "sort": "datedesc"})
    out = []
    for row in response["payload"].get("articles", []):
        stamp = row.get("seendate")
        seen = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat() if stamp else None
        title = row["title"]
        out.append(article(provider, response["fetched"], now, ticker=ticker, headline=title,
                           publisher=row.get("domain"), url=row.get("url"), first_seen=seen,
                           relevant=bool(re.search(rf"\b{re.escape(name)}\b", title, re.I))))
    return [row for row in out if row is not None]


def fed_news(router, provider, capability, asset, cutoff, *, ticker, now, **_):
    response = router.http(provider, FED_RSS)
    try:
        root = ElementTree.fromstring(response["payload"])
    except ElementTree.ParseError:
        raise ProviderError("invalid_upstream_data") from None
    out = []
    for item in root.findall("./channel/item")[:8]:
        stamp = item.findtext("pubDate")
        published = parsedate_to_datetime(stamp).isoformat() if stamp else None
        if published and (dt := timestamp(published, now)) and dt < now - timedelta(days=14):
            continue
        row = article(provider, response["fetched"], now, ticker=ticker, headline=item.findtext("title"),
                      publisher="Federal Reserve", url=item.findtext("link"), published=published)
        if row is not None:
            row.value["categories"] = ["macro_release"]
            out.append(row)
    return out


def _tokens(text):
    return set(re.findall(r"\w+", text.lower())) - {"the", "a", "of", "in", "to", "and", "for", "as", "on"}


def cluster(rows, now):
    """Group likely copies using canonical URLs and similar headlines within a bounded time window."""
    normalized = []
    for row in rows:
        if row.field == "filing":
            # Issuer submits 8-K metadata to the SEC. The category maps declared item codes.
            if row.published < now - timedelta(days=14):
                continue
            items = row.value["items"]
            row = row.model_copy(update={"field": "headline", "value": {
                "headline": f'SEC Form {row.value["form"]}' + (" · " + ", ".join(items) if items else ""),
                "publisher": "SEC EDGAR", "categories": [SEC_ITEMS[i] for i in items if i in SEC_ITEMS] or ["filing"],
                "entities": [], "content": "filing_metadata", "relevance": "issuer",
            }})
        if row.published and row.published < now - timedelta(days=14):
            continue
        normalized.append(row)
    normalized.sort(key=lambda r: (r.value["relevance"] == "issuer", r.published or datetime.min.replace(tzinfo=timezone.utc)),
                    reverse=True)
    groups = []
    for row in normalized:
        ts = row.published
        terms = _tokens(row.value["headline"])
        for group in groups:
            lead, prior_terms = group[0], _tokens(group[0].value["headline"])
            near = ts is None or lead.published is None or abs(ts - lead.published) <= timedelta(days=3)
            overlap = len(terms & prior_terms) / max(1, len(terms | prior_terms))
            if row.url == lead.url or (near and row.provider != "sec" and lead.provider != "sec" and overlap >= 0.8):
                group.append(row)
                break
        else:
            groups.append([row])
    return groups


ADAPTERS = (
    Adapter("gdelt", "1.1.0", {"news": ASSETS}, load=gdelt_news),
    Adapter("fed_rss", "1.0.0", {"news": ASSETS}, load=fed_news),
)
