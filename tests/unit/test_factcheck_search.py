"""Google Fact Check search: shorter keyword queries, no language filter as a fallback."""

from __future__ import annotations

import httpx
import pytest

from apps.api.evidence.link_check import validate_evidence_url
from apps.api.evidence.live_lookup import (
    FactCheckUnavailableError,
    build_search_keywords,
    lookup_google_factcheck,
)

POST = "5G टावर से कोरोना वायरस फैलता है"


def test_keywords_keep_short_terms_with_digits() -> None:
    assert build_search_keywords(POST).split()[0] == "5G"


@pytest.mark.asyncio
async def test_a_keyword_query_without_language_finds_what_the_sentence_misses() -> None:
    seen: list[tuple[str, str | None]] = []

    def google(request: httpx.Request) -> httpx.Response:
        query = request.url.params["query"]
        lang = request.url.params.get("languageCode")
        seen.append((query, lang))
        if query.startswith("5G") and query != POST and lang is None:
            review = {
                "url": "https://www.altnews.in/5g-corona-false",
                "title": "5G does not spread coronavirus",
                "publisher": {"name": "Alt News"},
                "textualRating": "False",
            }
            return httpx.Response(200, json={"claims": [{"text": POST, "claimReview": [review]}]})
        return httpx.Response(200, json={})

    found = await lookup_google_factcheck(
        POST, lang="hi", api_key="k", transport=httpx.MockTransport(google)
    )
    assert [c.publisher for c in found] == ["Alt News"]
    assert seen[0] == (POST, "hi")  # the full post, in its language, is still tried first


def _rated(claim_text: str) -> httpx.Response:
    review = {
        "url": "https://www.altnews.in/rbi-notes-false",
        "title": claim_text,
        "publisher": {"name": "Alt News"},
        "textualRating": "False",
    }
    return httpx.Response(200, json={"claims": [{"text": claim_text, "claimReview": [review]}]})


@pytest.mark.asyncio
async def test_a_keyword_hit_about_another_claim_loses_its_rating() -> None:
    post = "RBI has announced new 500 rupee notes with a fresh green design from next Monday"

    def google(request: httpx.Request) -> httpx.Response:
        if request.url.params["query"] == post:
            return httpx.Response(200, json={})
        return _rated("RBI to withdraw 500 rupee notes")  # shares the keywords, not the claim

    found = await lookup_google_factcheck(
        post, lang="en", api_key="k", transport=httpx.MockTransport(google)
    )
    assert [(c.publisher, c.verdict_hint) for c in found] == [("Alt News", None)]


FARMERS = "Government announces free electricity for all farmers in Punjab from January"


def _farmers(other_claim_fails: bool = False):
    def google(request: httpx.Request) -> httpx.Response:
        if request.url.params["query"] == FARMERS:  # the whole post finds another claim
            return _rated("Viral video of Punjab farmers protest is old")
        if other_claim_fails:
            raise httpx.ConnectTimeout("slow")
        return _rated("Punjab government free electricity for all farmers from January")

    return httpx.MockTransport(google)


@pytest.mark.asyncio
async def test_a_hit_about_another_claim_does_not_end_the_search() -> None:  # D19
    found = await lookup_google_factcheck(FARMERS, lang="en", api_key="k", transport=_farmers())
    assert [c.verdict_hint for c in found] == ["False"]
    assert "electricity" in found[0].snippet


@pytest.mark.asyncio
async def test_a_failed_search_after_only_other_claims_is_a_failure() -> None:
    # The failed search may have held the matching rating: never cache "nothing matched".
    with pytest.raises(FactCheckUnavailableError):
        await lookup_google_factcheck(
            FARMERS, lang="en", api_key="k", transport=_farmers(other_claim_fails=True)
        )


@pytest.mark.asyncio
async def test_a_one_word_match_loses_its_rating_even_for_the_whole_post() -> None:
    def google(request: httpx.Request) -> httpx.Response:
        return _rated("Lab-grown meat is made out of cancerous animal cells")

    found = await lookup_google_factcheck(
        "A photo of an animal", lang="en", api_key="k", transport=httpx.MockTransport(google)
    )
    assert [c.verdict_hint for c in found] == [None]


@pytest.mark.asyncio
async def test_a_hit_covering_half_the_post_keeps_its_rating() -> None:
    post = "RBI has announced new 500 rupee notes"

    def google(request: httpx.Request) -> httpx.Response:
        return _rated("RBI to withdraw 500 rupee notes")

    found = await lookup_google_factcheck(
        post, lang="en", api_key="k", transport=httpx.MockTransport(google)
    )
    assert [c.verdict_hint for c in found] == ["False"]


@pytest.mark.asyncio
async def test_one_failed_search_does_not_stop_the_others() -> None:
    def google(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("languageCode"):
            raise httpx.ConnectTimeout("slow")
        return _rated(POST)

    found = await lookup_google_factcheck(
        POST, lang="hi", api_key="k", transport=httpx.MockTransport(google)
    )
    assert [c.verdict_hint for c in found] == ["False"]


@pytest.mark.asyncio
async def test_no_search_starts_after_the_budget() -> None:
    calls: list[str] = []

    def google(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.params["query"])
        return httpx.Response(200, json={})

    with pytest.raises(FactCheckUnavailableError):  # not run is not the same as nothing found
        await lookup_google_factcheck(
            POST, lang="hi", api_key="k", budget=-1, transport=httpx.MockTransport(google)
        )
    assert calls == []


@pytest.mark.asyncio
async def test_link_check_identifies_itself() -> None:
    def site(request: httpx.Request) -> httpx.Response:
        ok = request.headers.get("user-agent", "").startswith("PramaanBot/")
        return httpx.Response(200 if ok else 403)

    result = await validate_evidence_url(
        "https://apnews.com/article/x",
        allowlist={"apnews.com"},
        transport=httpx.MockTransport(site),
        require_public_dns=False,
    )
    assert result.ok


@pytest.mark.asyncio
async def test_a_403_counts_only_when_the_caller_accepts_it() -> None:
    blocked = httpx.MockTransport(lambda _req: httpx.Response(403))
    missing = httpx.MockTransport(lambda _req: httpx.Response(404))
    url, allow = "https://www.boomlive.in/fact-check/x", {"boomlive.in"}
    kw = {"allowlist": allow, "require_public_dns": False}
    assert not (await validate_evidence_url(url, transport=blocked, **kw)).ok
    accepted = await validate_evidence_url(url, transport=blocked, accept_forbidden=True, **kw)
    assert accepted.ok and accepted.reason == "forbidden_accepted"
    assert not (await validate_evidence_url(url, transport=missing, accept_forbidden=True, **kw)).ok


def test_the_six_added_fact_checkers_are_allowlisted() -> None:
    from apps.api.evidence.link_check import get_allowlisted_domains, is_allowlisted_url

    allow = get_allowlisted_domains()
    for url in (
        "https://factcheck.afp.com/x",
        "https://www.indiatoday.in/fact-check/story/x",
        "https://www.thequint.com/news/webqoof/x",
        "https://newsmobile.in/articles/x",
        "https://fullfact.org/health/x",
        "https://www.snopes.com/fact-check/x",
    ):
        assert is_allowlisted_url(url, allow), url
