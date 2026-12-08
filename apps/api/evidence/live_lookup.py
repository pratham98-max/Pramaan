"""Live fact-check & allowlisted news lookups with graceful fallback."""

from __future__ import annotations

import hashlib
import os
import re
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

    news_query = build_search_keywords(query, max_terms=6)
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
