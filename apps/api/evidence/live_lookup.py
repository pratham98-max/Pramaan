"""Live fact-check & allowlisted news lookups with graceful fallback."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from apps.api.evidence.link_check import (
    get_allowlisted_domains,
    is_allowlisted_url,
    strip_tracking_params,
)
from apps.api.evidence.retrieve import EvidenceCandidate

GOOGLE_FACTCHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
NEWSAPI_ENDPOINT = "https://newsapi.org/v2/everything"
_RSS_CACHE_TTL_SECONDS = 900.0
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_ALLOWLISTED_RSS_FEEDS: tuple[tuple[str, str, str | None], ...] = (
    ("BBC News", "https://feeds.bbci.co.uk/news/rss.xml", "credible"),
    ("BBC India", "https://feeds.bbci.co.uk/news/world/asia/india/rss.xml", "credible"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss", "credible"),
    ("The Indian Express", "https://indianexpress.com/section/india/feed/", "credible"),
    ("NDTV", "https://feeds.feedburner.com/ndtvnews-india-news", "credible"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms", "credible"),
    (
        "Hindustan Times",
        "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml",
        "credible",
    ),
    ("Alt News", "https://www.altnews.in/feed/", None),
    ("Vishvas News", "https://www.vishvasnews.com/feed/", None),
)
_RSS_FEED_CACHE: dict[str, tuple[float, list[tuple[str, str, str, str, str, str | None]]]] = {}
_KEYWORD_RE = re.compile(r"\w+", re.UNICODE)
_QUERY_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "not",
        "but",
        "today",
        "news",
        "video",
        "photo",
        "image",
        "report",
        "reported",
        "says",
        "said",
        "share",
        "shared",
        "claim",
        "claims",
        "viral",
        "after",
        "before",
        "near",
        "over",
        "into",
        "about",
        "update",
        "latest",
        "breaking",
    }
)


def _doc_id_from_url(url: str) -> str:
    return f"live-{hashlib.sha256(url.encode()).hexdigest()[:12]}"


def build_search_keywords(text: str, max_terms: int = 6) -> str:
    """Extract concise non-stopword search keywords suitable for live API queries."""
    tokens = _KEYWORD_RE.findall(text)
    selected: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        lower = tok.lower()
        if len(lower) < 3 or lower in _QUERY_STOPWORDS or lower in seen:
            continue
        seen.add(lower)
        selected.append(tok)
        if len(selected) >= max_terms:
            break
    return " ".join(selected) if selected else " ".join(text.split())[:120]


async def lookup_google_factcheck(
    query: str,
    *,
    lang: str | None = None,
    api_key: str | None = None,
    max_results: int = 5,
    timeout: float = 5.0,
    transport: httpx.AsyncBaseTransport | None = None,
    allowlist: set[str] | None = None,
) -> list[EvidenceCandidate]:
    """Query Google Fact Check Tools API and return allowlisted EvidenceCandidates."""
    key = api_key if api_key is not None else os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip()
    if not key or not query.strip():
        return []

    kw_query = build_search_keywords(query, max_terms=6)
    search_terms = [query[:200]]
    if kw_query and kw_query.lower() != query[:200].strip().lower() and len(query.split()) > 6:
        search_terms.append(kw_query)

    payload: dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            for term in search_terms:
                params: dict[str, str | int] = {"query": term, "key": key, "pageSize": max_results}
                if lang:
                    params["languageCode"] = lang
                resp = await client.get(GOOGLE_FACTCHECK_ENDPOINT, params=params)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                if isinstance(data, dict) and data.get("claims"):
                    payload = data
                    break
    except (httpx.HTTPError, ValueError):
        return []

    domains = allowlist if allowlist is not None else get_allowlisted_domains()
    candidates: list[EvidenceCandidate] = []
    for claim in payload.get("claims", []) if isinstance(payload, dict) else []:
        claim_text = str(claim.get("text", "")).strip()
        for review in claim.get("claimReview", []):
            raw_url = str(review.get("url", "")).strip()
            clean_url = strip_tracking_params(raw_url)
            if not clean_url or not is_allowlisted_url(clean_url, domains):
                continue
            publisher = str(
                review.get("publisher", {}).get("name")
                or urlparse(clean_url).hostname
                or "FactCheck"
            )
            title = str(review.get("title") or claim_text or publisher).strip()
            date = str(review.get("reviewDate") or "1970-01-01")[:10]
            rating = str(review.get("textualRating", "")).strip() or None
            candidates.append(
                EvidenceCandidate(
                    doc_id=_doc_id_from_url(clean_url),
                    title=title[:300],
                    url=clean_url,
                    publisher=publisher[:120],
                    date=date,
                    snippet=(claim_text or title)[:400],
                    similarity=0.80,
                    source_type="factcheck_api",
                    verdict_hint=rating,
                )
            )
    return candidates


def build_boolean_news_query(text: str, max_terms: int = 5) -> str:
    """Build a NewsAPI boolean query avoiding overly strict multi-word AND failures."""
    kws = build_search_keywords(text, max_terms=max_terms).split()
    if len(kws) <= 3:
        return " ".join(kws)
    return f"{kws[0]} AND ({' OR '.join(kws[1:])})"


def _parse_rss_date(raw_date: str | None) -> str:
    if not raw_date:
        return "1970-01-01"
    try:
        return parsedate_to_datetime(raw_date).date().isoformat()
    except (TypeError, ValueError):
        return raw_date[:10] if len(raw_date) >= 10 else "1970-01-01"


async def _fetch_rss_entries(
    publisher: str,
    feed_url: str,
    hint: str | None,
    *,
    timeout: float,
    transport: httpx.AsyncBaseTransport | None,
) -> list[tuple[str, str, str, str, str, str | None]]:
    now = time.monotonic()
    if transport is None and feed_url in _RSS_FEED_CACHE:
        ts, cached_rows = _RSS_FEED_CACHE[feed_url]
        if now - ts < _RSS_CACHE_TTL_SECONDS:
            return cached_rows

    rows: list[tuple[str, str, str, str, str, str | None]] = []
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, transport=transport
        ) as client:
            resp = await client.get(feed_url, headers={"User-Agent": "PramaanBot/1.0"})
        if resp.status_code != 200 or len(resp.content) > 2 * 1024 * 1024:
            return []
        root = ET.fromstring(resp.text)
        for item in root.findall(".//item")[:50]:
            title = " ".join((item.findtext("title") or "").split())
            link = strip_tracking_params((item.findtext("link") or "").strip())
            if not title or not link:
                continue
            raw_desc = item.findtext("description") or ""
            snippet = " ".join(_HTML_TAG_RE.sub(" ", raw_desc).split()) or title
            pub_date = _parse_rss_date(item.findtext("pubDate"))
            rows.append((publisher, link, title[:300], f"{title}. {snippet}"[:400], pub_date, hint))
            if len(rows) >= 50:
                break
        if transport is None and rows:
            _RSS_FEED_CACHE[feed_url] = (now, rows)
    except (httpx.HTTPError, ET.ParseError, ValueError):
        return []
    return rows


async def lookup_allowlisted_rss(
    query: str,
    *,
    max_results: int = 5,
    timeout: float = 2.5,
    transport: httpx.AsyncBaseTransport | None = None,
    allowlist: set[str] | None = None,
) -> list[EvidenceCandidate]:
    """Query cached official RSS feeds from allowlisted news outlets and fact-checkers."""
    q_terms = {t.lower() for t in build_search_keywords(query, max_terms=8).split() if len(t) > 2}
    if not q_terms:
        return []

    domains = allowlist if allowlist is not None else get_allowlisted_domains()
    batches = await asyncio.gather(
        *[
            _fetch_rss_entries(pub, url, hint, timeout=timeout, transport=transport)
            for pub, url, hint in _ALLOWLISTED_RSS_FEEDS
        ],
        return_exceptions=True,
    )

    scored: list[tuple[float, EvidenceCandidate]] = []
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for publisher, link, title, snippet, pub_date, hint in batch:
            if not is_allowlisted_url(link, domains):
                continue
            item_terms = {t.lower() for t in _KEYWORD_RE.findall(snippet) if len(t) > 2}
            shared = q_terms & item_terms
            overlap = len(shared) / max(1, len(q_terms))
            if overlap < 0.30 or (len(q_terms) >= 4 and len(shared) < 2):
                continue
            scored.append(
                (
                    overlap,
                    EvidenceCandidate(
                        doc_id=_doc_id_from_url(link),
                        title=title,
                        url=link,
                        publisher=publisher,
                        date=pub_date,
                        snippet=snippet,
                        similarity=round(min(0.95, 0.55 + 0.4 * overlap), 4),
                        source_type="rss",
                        verdict_hint=hint,
                    ),
                )
            )
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [cand for _score, cand in scored[:max_results]]


async def lookup_allowlisted_news(
    query: str,
    *,
    lang: str | None = None,
    api_key: str | None = None,
    max_results: int = 5,
    timeout: float = 5.0,
    transport: httpx.AsyncBaseTransport | None = None,
    allowlist: set[str] | None = None,
) -> list[EvidenceCandidate]:
    """Query NewsAPI restricted to allowlisted news domains."""
    key = api_key if api_key is not None else os.getenv("NEWS_API_KEY", "").strip()
    if not key or not query.strip():
        return []

    domains = allowlist if allowlist is not None else get_allowlisted_domains(("news_outlets",))
    if not domains:
        domains = get_allowlisted_domains()
    if not domains:
        return []

    news_query = build_boolean_news_query(query, max_terms=5)
    params: dict[str, str | int] = {
        "q": news_query[:200],
        "domains": ",".join(sorted(domains)[:20]),
        "pageSize": max_results,
        "sortBy": "relevancy",
        "apiKey": key,
    }
    if lang == "en":
        params["language"] = "en"

    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            resp = await client.get(NEWSAPI_ENDPOINT, params=params)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    candidates: list[EvidenceCandidate] = []
    for art in payload.get("articles", []) if isinstance(payload, dict) else []:
        clean_url = strip_tracking_params(str(art.get("url", "")).strip())
        if not clean_url or not is_allowlisted_url(clean_url, domains):
            continue
        title = str(art.get("title") or "").strip()
        if not title:
            continue
        publisher = str(art.get("source", {}).get("name") or urlparse(clean_url).hostname or "News")
        date = str(art.get("publishedAt") or "1970-01-01")[:10]
        desc = str(art.get("description") or title).strip()
        candidates.append(
            EvidenceCandidate(
                doc_id=_doc_id_from_url(clean_url),
                title=title[:300],
                url=clean_url,
                publisher=publisher[:120],
                date=date,
                snippet=desc[:400],
                similarity=0.72,
                source_type="news_api",
            )
        )
    return candidates


def dedupe_candidates(candidates: list[EvidenceCandidate]) -> list[EvidenceCandidate]:
    """Deduplicate evidence candidates by normalized URL, retaining highest similarity."""
    by_url: dict[str, EvidenceCandidate] = {}
    for cand in candidates:
        norm = strip_tracking_params(cand.url)
        existing = by_url.get(norm)
        if existing is None or cand.similarity > existing.similarity:
            by_url[norm] = cand
    return sorted(by_url.values(), key=lambda c: c.similarity, reverse=True)
