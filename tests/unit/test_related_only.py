"""Matched fact-checks are shown as related and never judged or counted as evidence."""

from types import SimpleNamespace

import httpx
import pytest

from apps.api.branches.base import BranchResult
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.reverse_image import ReverseImageMatch, StaleImageResult
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.explain.reasons import REASON_TEMPLATES, build_reasons
from apps.api.fusion.early import CombinedVerdict, combine_branch_results
from apps.api.llm.mm_verifier import MMVerifierOutput
from apps.api.routers.verify import _gather_evidence
from apps.api.schemas.verify import EvidenceItem


def _debunk(hint: str | None = None) -> EvidenceCandidate:
    return EvidenceCandidate(
        doc_id="d1",
        title="फैक्ट चेक: पुल का वीडियो पुराना है",
        url="https://www.altnews.in/x",
        publisher="Alt News",
        date="2019-01-01",
        snippet="यह वीडियो कोलकाता का है।",
        similarity=0.9,
        verdict_hint=hint,
    )


async def _gather(cand: EvidenceCandidate, classifier: object) -> list[EvidenceItem]:
    empty = httpx.MockTransport(lambda _req: httpx.Response(200, json={}))
    state = SimpleNamespace(
        retriever=SimpleNamespace(retrieve=lambda query, top_k: [cand], min_similarity=0.5),
        stance_classifier=classifier,
        factcheck_transport=empty,
        news_transport=empty,
        skip_link_http_check=True,
    )
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    claim = "A bridge collapsed in Pune"
    items, _, _ = await _gather_evidence(request=request, claims=[claim], lang="en", text=claim)
    return items


def _fuse(
    evidence: list[EvidenceItem],
    *,
    stale: bool = False,
    mm: MMVerifierOutput | None = None,
    allowlisted: bool = False,
    text_score: float = 0.99,
) -> CombinedVerdict:
    skipped = BranchResult(score=0.0, status="skipped", summary="No image")
    return combine_branch_results(
        text_res=BranchResult(score=text_score, status="ok", summary="t"),
        image_res=skipped,
        consistency_res=skipped,
        metadata_res=BranchResult(
            score=0.85, status="ok", summary="m", features={"allowlisted_source": allowlisted}
        ),
        evidence=evidence,
        stale_result=StaleImageResult(
            stale,
            None,
            None,
            None,
            ReverseImageMatch("https://boomlive.in/x", "BOOM", "2019-08-01") if stale else None,
        ),
        mm_output=mm,
    )


@pytest.mark.asyncio
async def test_unrated_corpus_hit_is_related_without_the_classifier() -> None:
    def fail(*_a: object, **_k: object) -> str:
        raise AssertionError("classifier called")

    items = await _gather(_debunk(), SimpleNamespace(classify=fail))
    assert [i.stance for i in items] == ["related"]


@pytest.mark.asyncio
async def test_cross_language_match_is_not_dropped_by_word_overlap() -> None:
    items = await _gather(_debunk(), LexicalStanceClassifier())
    assert [i.stance for i in items] == ["related"]


@pytest.mark.asyncio
async def test_rated_corpus_hit_is_still_classified() -> None:
    clf = SimpleNamespace(classify=lambda *_a, **_k: "contradicts")
    items = await _gather(_debunk("False"), clf)
    assert [i.stance for i in items] == ["contradicts"]


@pytest.mark.asyncio
async def test_matched_debunk_with_high_text_score_stays_uncertain() -> None:
    verdict = _fuse(await _gather(_debunk(), LexicalStanceClassifier()))
    assert verdict.band == "uncertain" and verdict.score <= 59
    assert verdict.insufficient_evidence is True


@pytest.mark.asyncio
@pytest.mark.parametrize("allowlisted", [False, True])
@pytest.mark.parametrize("text_score", [0.05, 0.5, 0.99])
async def test_related_only_scores_like_no_evidence(allowlisted: bool, text_score: float) -> None:
    items = await _gather(_debunk(), None)
    related = _fuse(items, allowlisted=allowlisted, text_score=text_score)
    none = _fuse([], allowlisted=allowlisted, text_score=text_score)
    assert (related.score, related.band) == (none.score, none.band)
    assert related.retrieval_score == 0.5 and related.insufficient_evidence is True
    assert "RELATED_FACTCHECKS" in related.reason_flags
    assert "NO_SUPPORTING_SOURCES" not in related.reason_flags
    assert ("ALLOWLISTED_PUBLISHER" in related.reason_flags) is allowlisted


@pytest.mark.asyncio
async def test_image_flags_still_apply_with_related_evidence() -> None:
    items = await _gather(_debunk(), None)
    stale = _fuse(items, stale=True)
    assert stale.score <= 28 and stale.insufficient_evidence is False
    fake = MMVerifierOutput(
        claim="c",
        supported="insufficient",
        confidence=0.9,
        rationale="AI image.",
        cited_doc_ids=[],
        image_assessment="ai_generated",
    )
    ai = _fuse(items, mm=fake)
    assert ai.band == "uncertain" and ai.insufficient_evidence is True


def test_related_factchecks_reason_in_every_language() -> None:
    messages = REASON_TEMPLATES["RELATED_FACTCHECKS"].messages
    assert set(messages) == {"en", "mr", "hi", "ta", "bn"}
    assert messages["en"] == "We found related sources. Read them before trusting this post."
    for lang, text in messages.items():
        assert build_reasons(["RELATED_FACTCHECKS"], lang=lang)[0].text == text
