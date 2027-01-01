"""A fact-checker never supports a claim by wording alone, and its rating is not lost."""

from types import SimpleNamespace

import httpx
import pytest

from apps.api.evidence.live_lookup import dedupe_candidates
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.routers.verify import _gather_evidence

CLAIM = "Government giving free laptops to all students"
DENIAL = "No official scheme: government giving free laptops to all students message is a scam"
NEUTRAL = "Official: government giving free laptops to all students"


@pytest.mark.parametrize(
    ("evidence", "hint", "source", "expected"),
    [
        (DENIAL, None, "rss", "related"),
        (NEUTRAL, None, "rss", "related"),
        (NEUTRAL, "Incorrect", "factcheck_api", "contradicts"),
        (NEUTRAL, "Scam", "factcheck_api", "contradicts"),
        (NEUTRAL, "Old video", "factcheck_api", "contradicts"),
        (NEUTRAL, None, "factcheck_api", "related"),
        (NEUTRAL, "गलत", "factcheck_api", "contradicts"),
        (NEUTRAL, "Partly true", "factcheck_api", "related"),
        (NEUTRAL, "Not confirmed", "factcheck_api", "related"),
        (NEUTRAL, "True", "factcheck_api", "supports"),
        (NEUTRAL, "Correct.", "factcheck_api", "supports"),
        # News carries no rating, so its wording never judges.
        (NEUTRAL, "credible", "rss", "related"),
        (DENIAL, "credible", "rss", "related"),
        (DENIAL, None, "news_api", "related"),
    ],
)
def test_fact_checker_stance(evidence: str, hint: str | None, source: str, expected: str) -> None:
    assert LexicalStanceClassifier().classify(CLAIM, evidence, hint, source) == expected


def _cand(source: str, hint: str | None, similarity: float) -> EvidenceCandidate:
    url = "https://www.altnews.in/x"
    return EvidenceCandidate("d", "t", url, "Alt News", "2026-01-01", "s", similarity, source, hint)


@pytest.mark.parametrize("other", ["rss", "corpus"])
def test_rated_fact_check_beats_an_unrated_copy_of_the_same_url(other: str) -> None:
    rated = _cand("factcheck_api", "False", 0.80)
    copy = _cand(other, None, 0.95)
    assert dedupe_candidates([rated, copy]) == [rated]
    assert dedupe_candidates([copy, rated]) == [rated]


@pytest.mark.asyncio
async def test_rated_fact_check_is_not_cut_by_five_stronger_rss_hits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "dummy")
    url = "https://www.altnews.in/rated"
    review = {"url": url, "title": CLAIM, "textualRating": "False"}
    reply = {"claims": [{"text": CLAIM, "claimReview": [review]}]}
    feed = "".join(
        f"<item><title>{CLAIM}</title><link>https://www.thehindu.com/{i}</link></item>"
        for i in range(5)
    )
    rss = f"<rss><channel>{feed}</channel></rss>"
    state = SimpleNamespace(
        stance_classifier=LexicalStanceClassifier(),
        factcheck_transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=reply)),
        news_transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={})),
        rss_transport=httpx.MockTransport(lambda _req: httpx.Response(200, text=rss)),
        skip_link_http_check=True,
    )
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    items, _, _ = await _gather_evidence(request=request, claims=[CLAIM], lang="en", text=CLAIM)
    assert len(items) == 5
    assert (str(items[0].url), items[0].stance) == (url, "contradicts")
