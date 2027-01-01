"""Live fact-check & allowlisted news lookups with graceful fallback."""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import os
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from apps.api.core.lang import WORD_RE
from apps.api.evidence.link_check import (
    get_allowlisted_domains,
    is_allowlisted_url,
    strip_tracking_params,
)
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.stance import content_tokens

GOOGLE_FACTCHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
GOOGLE_PICTURE_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:imageSearch"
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
    tokens = WORD_RE.findall(text)
    selected: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        lower = tok.lower()
        too_short = len(lower) < 3 and not any(ch.isdigit() for ch in lower)
        if too_short or lower in _QUERY_STOPWORDS or lower in seen:
            continue
        seen.add(lower)
        selected.append(tok)
        if len(selected) >= max_terms:
            break
    return " ".join(selected) if selected else " ".join(text.split())[:120]


class FactCheckUnavailableError(Exception):
    """A fact-check search failed, so finding nothing does not mean there is nothing."""


class SearchIncompleteError(FactCheckUnavailableError):
    """Some searches failed or did not run; `found` holds what the others returned."""

    def __init__(self, found: list[EvidenceCandidate]) -> None:
        super().__init__("a search failed")
        self.found = found


async def lookup_google_factcheck(
    query: str,
    *,
    lang: str | None = None,
    api_key: str | None = None,
    max_results: int = 5,
    timeout: float = 5.0,
    transport: httpx.AsyncBaseTransport | None = None,
    allowlist: set[str] | None = None,
    budget: float = 8.0,
) -> list[EvidenceCandidate]:
    """Query Google Fact Check Tools API and return allowlisted EvidenceCandidates.

    Up to six searches run one after another; no new one starts after `budget` seconds.

    Raises:
        FactCheckUnavailableError: there is no API key.
        SearchIncompleteError: no matching rating was found, and a search failed or did not run.
    """
    key = api_key if api_key is not None else os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip()
    if not query.strip():
        return []
    if not key:
        raise FactCheckUnavailableError("GOOGLE_FACTCHECK_API_KEY is not set")

    # Google's search is literal: a whole post often finds nothing while a few keywords do.
    terms = [query[:200], build_search_keywords(query, 6), build_search_keywords(query, 3)]
    tried: set[tuple[str, str | None]] = set()
    deadline = time.monotonic() + budget
    domains = allowlist if allowlist is not None else get_allowlisted_domains()
    failed = False
    other_claims: list[EvidenceCandidate] = []  # shown as related if nothing matches the post
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            for term in terms:
                for language in dict.fromkeys([lang, None]):  # then without the language filter
                    if (term, language) in tried or not term.strip():
                        continue
                    if time.monotonic() > deadline:
                        failed = True  # the searches that did not run may hold the rating
                        break
                    tried.add((term, language))
                    params: dict[str, str | int] = {
                        "query": term,
                        "key": key,
                        "pageSize": max_results,
                    }
                    if language:
                        params["languageCode"] = language
                    try:
                        resp = await client.get(GOOGLE_FACTCHECK_ENDPOINT, params=params)
                        payload = resp.json() if resp.status_code == 200 else None
                    except (httpx.HTTPError, ValueError):
                        payload = None
                    if payload is None:
                        failed = True
                        continue  # one failed search should not end the others
                    found = _drop_loose_ratings(query, _factcheck_candidates(payload, domains))
                    if any(c.verdict_hint for c in found):  # a rating that matches the post
                        return found
                    other_claims = other_claims or found  # a shorter search may still match
    except (httpx.HTTPError, ValueError):
        failed = True
    if failed:  # the failed search may have held the matching rating
        raise SearchIncompleteError(other_claims)
    return other_claims


async def lookup_factchecks_by_picture(
    image_url: str, *, timeout: float = 8.0, transport: httpx.AsyncBaseTransport | None = None
) -> list[EvidenceCandidate]:
    """Fact-checks that show the picture at this public address; Google loads it from there.

    The same picture can carry another claim, so a rating counts only if the AI confirms it. 404
    means Google could not load the picture, as when its site blocks programs.
    """
    key = os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip()
    if not key or len(image_url) > 2048:
        return []
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        resp = await client.get(GOOGLE_PICTURE_ENDPOINT, params={"imageUri": image_url, "key": key})
    if resp.status_code == 404:
        return []
    if resp.status_code != 200:  # without the address and the key, which are in httpx's message
        raise FactCheckUnavailableError(f"picture search answered {resp.status_code}")
    results = resp.json().get("results") or []
    found = _factcheck_candidates(
        {"claims": [result.get("claim") for result in results]}, get_allowlisted_domains()
    )
    # The same picture says more than a similar claim, so it goes before Google's file in the list.
    # At most three: only five sources go to the AI, and a much used picture has many fact-checks.
    return [dataclasses.replace(cand, by_meaning=True, similarity=0.95) for cand in found[:3]]


# Google returns claims that share words with the search, not necessarily the post's claim:
# "Chandrayaan landing video is fake" for "Chandrayaan-3 landed", "animal cells" for "a photo of
# an animal". A rating counts only if the checked claim covers half the post's content words and
# at least two of them. ponytail: word overlap; a claim-matching model would be stricter.
RATING_MIN_OVERLAP = 0.5
RATING_MIN_SHARED_WORDS = 2


def _drop_loose_ratings(post: str, found: list[EvidenceCandidate]) -> list[EvidenceCandidate]:
    """Keep every hit, but only as "related" unless its checked claim matches the post."""
    post_tokens = content_tokens(post)
    kept: list[EvidenceCandidate] = []
    for c in found:
        shared = post_tokens & content_tokens(c.snippet)
        if len(shared) < max(RATING_MIN_SHARED_WORDS, RATING_MIN_OVERLAP * len(post_tokens)):
            c = dataclasses.replace(c, verdict_hint=None)
        kept.append(c)
    return kept


def _factcheck_candidates(payload: Any, domains: set[str]) -> list[EvidenceCandidate]:
    """Allowlisted fact-check reviews in one Google Fact Check Tools response."""
    candidates: list[EvidenceCandidate] = []
    for claim in (payload.get("claims") or []) if isinstance(payload, dict) else []:
        reviews = claim.get("claimReview") if isinstance(claim, dict) else None
        for review in reviews if isinstance(reviews, list) else []:
            try:
                candidate = _factcheck_candidate(claim, review, domains)
            except (AttributeError, TypeError, ValueError):
                continue  # one malformed review should not lose the others
            if candidate is not None:
                candidates.append(candidate)
    return candidates


def _factcheck_candidate(
    claim: dict[str, Any], review: dict[str, Any], domains: set[str]
) -> EvidenceCandidate | None:
    claim_text = str(claim.get("text") or "").strip()
    clean_url = strip_tracking_params(str(review.get("url") or "").strip())
    if not clean_url or not is_allowlisted_url(clean_url, domains):
        return None
    publisher = str(
        (review.get("publisher") or {}).get("name") or urlparse(clean_url).hostname or "FactCheck"
    )
    title = str(review.get("title") or claim_text or publisher).strip()
    return EvidenceCandidate(
        doc_id=_doc_id_from_url(clean_url),
        title=title[:300],
        url=clean_url,
        publisher=publisher[:120],
        date=str(review.get("reviewDate") or "unknown")[:10],
        snippet=(claim_text or title)[:400],
        similarity=0.80,
        source_type="factcheck_api",
        verdict_hint=str(review.get("textualRating") or "").strip() or None,
    )


def build_boolean_news_query(text: str, max_terms: int = 5) -> str:
    """Build a NewsAPI boolean query avoiding overly strict multi-word AND failures."""
    kws = build_search_keywords(text, max_terms=max_terms).split()
    if len(kws) <= 3:
        return " ".join(kws)
    return f"{kws[0]} AND ({' OR '.join(kws[1:])})"


def _parse_rss_date(raw_date: str | None) -> str:
    if not raw_date:
        return "unknown"
    try:
        return parsedate_to_datetime(raw_date).date().isoformat()
    except (TypeError, ValueError):
        return raw_date[:10] if len(raw_date) >= 10 else "unknown"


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
            item_terms = {t.lower() for t in WORD_RE.findall(snippet) if len(t) > 2}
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
        raw_url = str(art.get("url") or "").strip() if isinstance(art, dict) else ""
        if not is_allowlisted_url(raw_url, domains):
            continue
        clean_url = strip_tracking_params(raw_url)
        title = str(art.get("title") or "").strip()
        if not title:
            continue
        source = art.get("source")
        name = source.get("name") if isinstance(source, dict) else None
        publisher = str(name or urlparse(clean_url).hostname or "News")
        date = str(art.get("publishedAt") or "unknown")[:10]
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


def is_rated_factcheck(cand: EvidenceCandidate) -> bool:
    """A Google Fact Check result that carries the publisher's rating."""
    return cand.source_type == "factcheck_api" and bool(cand.verdict_hint)


def dedupe_candidates(candidates: list[EvidenceCandidate]) -> list[EvidenceCandidate]:
    """Deduplicate by normalized URL: a rated fact-check wins, then live over corpus, then one the
    post's own words found (it counts without the AI), then similarity."""

    def rank(cand: EvidenceCandidate) -> tuple[bool, bool, bool, bool, float]:
        return (
            is_rated_factcheck(cand),
            cand.source_type != "corpus",
            not cand.by_meaning,
            not cand.english_claim,
            cand.similarity,
        )

    by_url: dict[str, EvidenceCandidate] = {}
    for cand in candidates:
        norm = strip_tracking_params(cand.url)
        existing = by_url.get(norm)
        if existing is None or rank(cand) > rank(existing):
            by_url[norm] = cand
    return sorted(by_url.values(), key=lambda c: c.similarity, reverse=True)
