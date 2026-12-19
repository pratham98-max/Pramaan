"""Corpus matches never displace live results from the evidence list."""

from types import SimpleNamespace

import httpx
import pytest

from apps.api.branches.base import BranchResult
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.reverse_image import StaleImageResult
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.fusion.early import combine_branch_results
from apps.api.routers.verify import _gather_evidence
from apps.api.schemas.verify import EvidenceItem

CLAIM = "Bridge collapsed in Pune today"
LIVE_URL = "https://www.altnews.in/live"


def _corpus(url: str) -> EvidenceCandidate:
    return EvidenceCandidate(url, "t", url, "Alt News", "2019-01-01", "s", 0.86)


CORPUS = [_corpus(f"https://www.altnews.in/{i}") for i in range(5)]


async def _gather(
    corpus: list[EvidenceCandidate],
    monkeypatch: pytest.MonkeyPatch,
    checked: str = CLAIM,
) -> list[EvidenceItem]:
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "dummy")
    review = {"url": LIVE_URL, "title": checked, "textualRating": "False"}
    reply = {"claims": [{"text": checked, "claimReview": [review]}]}
    state = SimpleNamespace(
        retriever=SimpleNamespace(retrieve=lambda query, top_k: corpus, min_similarity=0.8467),
        stance_classifier=LexicalStanceClassifier(),
        factcheck_transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=reply)),
        news_transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={})),
        skip_link_http_check=True,
    )
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    items, _, _ = await _gather_evidence(request=request, claims=[CLAIM], lang="en", text=CLAIM)
    return items


@pytest.mark.asyncio
async def test_live_fact_check_survives_five_corpus_hits_and_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = await _gather(CORPUS, monkeypatch)
    assert [i.stance for i in items] == ["contradicts", "related", "related", "related"]
    assert str(items[0].url) == LIVE_URL
    skipped = BranchResult(score=0.0, status="skipped", summary="No image")
    verdict = combine_branch_results(
        text_res=BranchResult(score=0.99, status="ok", summary="t"),
        image_res=skipped,
        consistency_res=skipped,
        metadata_res=BranchResult(score=0.85, status="ok", summary="m"),
        evidence=items,
        stale_result=StaleImageResult(False, None, None, None, None),
    )
    assert "CONTRADICTING_SOURCES" in verdict.reason_flags
    assert verdict.insufficient_evidence is False and verdict.score <= 30


@pytest.mark.asyncio
async def test_corpus_copy_of_a_live_url_does_not_replace_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = await _gather([_corpus(LIVE_URL)], monkeypatch)
    assert [(str(i.url), i.stance) for i in items] == [(LIVE_URL, "contradicts")]


@pytest.mark.asyncio
async def test_dropped_live_hit_leaves_corpus_matches_capped_at_three(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = await _gather(CORPUS, monkeypatch, checked="Ocean tide levels in Pacific")
    assert [str(i.url) for i in items] == [c.url for c in CORPUS[:3]]
