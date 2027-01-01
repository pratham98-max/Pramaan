"""What an audience notices: odd photos, forwarding lines, unclear messages, other languages."""

from __future__ import annotations

import base64
import json
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import httpx
import numpy as np
import pytest
from PIL import Image, ImageDraw

from apps.api.branches import image as image_branch
from apps.api.branches.base import BranchResult
from apps.api.branches.image import ImageBranch, strip_exif_bytes
from apps.api.evidence.claim_extract import extract_claims
from apps.api.evidence.live_lookup import dedupe_candidates
from apps.api.evidence.retrieve import EvidenceCandidate, LocalCorpusRetriever
from apps.api.evidence.reverse_image import ReverseImageMatch, StaleImageResult
from apps.api.explain.gradcam import generate_gradcam_overlay
from apps.api.explain.reasons import build_reasons
from apps.api.fusion.early import CombinedVerdict, combine_branch_results
from apps.api.llm import mm_verifier
from apps.api.llm.mm_verifier import (
    MMVerifierOutput,
    build_grounded_prompt,
    sanitize_mm_verifier_output,
)
from apps.api.routers import verify
from apps.api.schemas.verify import EvidenceItem, EvidenceStance

NO_OLD_PHOTO = StaleImageResult(False, None, None, None, None)


# Photos


def _sideways_photo() -> bytes:
    """A phone photo stored lying down, with the tag that says how to turn it."""
    img = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(img).rectangle((0, 0, 100, 100), fill="black")
    exif = Image.Exif()
    exif[274] = 6
    out = BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_a_phone_photo_is_checked_the_right_way_up() -> None:
    photo = _sideways_photo()
    with Image.open(BytesIO(strip_exif_bytes(photo))) as sent:
        assert sent.size == (300, 400)
        assert sent.getpixel((290, 10))[0] < 50 < sent.getpixel((10, 10))[0]
    overlay = generate_gradcam_overlay(photo, edit_map=np.zeros((400, 300), dtype=np.float32))
    with Image.open(BytesIO(base64.b64decode(overlay.png_base64))) as drawn:
        assert drawn.size == (300, 400)  # as the browser shows the photo it is laid over


def test_text_on_a_transparent_background_stays_readable() -> None:
    logo = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle((100, 100, 200, 200), fill=(0, 0, 0, 255))
    out = BytesIO()
    logo.save(out, "PNG")
    with Image.open(BytesIO(strip_exif_bytes(out.getvalue()))) as sent:
        assert sent.getpixel((10, 10)) == (255, 255, 255)
        assert sent.getpixel((150, 150)) == (0, 0, 0)


@pytest.mark.parametrize(("trufor_score", "flagged"), [(0.1, False), (0.95, True)])
def test_a_drawn_poster_is_not_called_edited(
    monkeypatch: pytest.MonkeyPatch, trufor_score: float, flagged: bool
) -> None:
    trufor = SimpleNamespace(predict=lambda _: (trufor_score, np.zeros((9, 9), np.float32)))
    monkeypatch.setattr(image_branch, "load_trufor", lambda _: trufor)
    poster = Image.new("RGB", (400, 400), (0, 0, 200))
    draw = ImageDraw.Draw(poster)
    for x in range(0, 400, 6):
        draw.line((x, 0, x, 400), fill=(255, 255, 0), width=2)
    out = BytesIO()
    poster.save(out, "PNG")
    result = ImageBranch().predict({"image_bytes": out.getvalue()})
    assert result.features["ela"]["ela_p95"] >= 35  # the old rule called this edited
    assert result.features["manipulation_flag"] is flagged


# Which sentence is checked


@pytest.mark.parametrize(
    ("post", "claim"),
    [
        (
            "COVID vaccines cause infertility. Share this with 25 friends before it is deleted",
            "COVID vaccines cause infertility",
        ),
        (
            "गर्म पानी पीने से कोरोना मर जाता है। इस संदेश को 25 लोगों को शेयर करें",
            "गर्म पानी पीने से कोरोना मर जाता है",
        ),
        (
            "कोरोना लस घेतल्याने वंध्यत्व येते. हा मेसेज 25 जणांना शेअर करा",
            "कोरोना लस घेतल्याने वंध्यत्व येते",
        ),
        (
            "தடுப்பூசி மலட்டுத்தன்மையை ஏற்படுத்தும் என்கிறார்கள். இதை 25 நண்பர்களுக்கு பகிருங்கள்",
            "தடுப்பூசி மலட்டுத்தன்மையை ஏற்படுத்தும் என்கிறார்கள்",
        ),
        ("The U.S. has banned TikTok", "The U.S. has banned TikTok"),
        # Not forwarding lines: share prices, and a long sentence that holds the claim too
        ("Share prices fell 20% on Monday. Traders are worried", "Share prices fell 20% on Monday"),
    ],
)
def test_the_claim_is_searched_not_the_line_that_asks_to_forward_it(post: str, claim: str) -> None:
    assert extract_claims(post)[0] == claim


# Google's fact-check file


def _hit(**changes: Any) -> EvidenceCandidate:
    fields: dict[str, Any] = {
        "doc_id": "d",
        "title": "t",
        "url": "https://www.boomlive.in/x",
        "publisher": "BOOM",
        "date": "2024-01-01",
        "snippet": "s",
        "similarity": 0.8,
        "source_type": "factcheck_api",
        "verdict_hint": "False",
    }
    return EvidenceCandidate(**(fields | changes))


def test_a_match_by_the_posts_own_words_beats_the_same_page_found_by_meaning() -> None:
    own, by_meaning = _hit(), _hit(similarity=0.93, by_meaning=True)
    translated = _hit(similarity=0.8, english_claim="Garlic cures dengue")
    for order in ([own, by_meaning, translated], [translated, by_meaning, own]):
        assert dedupe_candidates(order) == [own]


@pytest.mark.parametrize(("similarity", "shown"), [(0.86, 1), (0.84, 0)])
def test_an_unrelated_fact_check_from_the_file_is_not_shown(similarity: float, shown: int) -> None:
    doc = SimpleNamespace(
        doc_id="d", title="t", url="u", source="s", published_at="2024", text="x", label="False"
    )
    index: Any = SimpleNamespace(docs=[doc], search=lambda _, top_k: [(doc, similarity)])
    embedder: Any = SimpleNamespace(model_name="e5", encode_queries=lambda _: [None])
    assert len(LocalCorpusRetriever(index, embedder, by_meaning=True).retrieve("cake", 4)) == shown


# Hindi in English letters


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("post", "translated"),
    [
        ("Garam paani peene se corona virus mar jata hai", True),
        ("Garam pani pyalyane corona marto ani bara hoto", True),
        ("Drinking hot water kills the coronavirus", False),
    ],
)
async def test_hindi_in_english_letters_is_searched_in_english_too(
    monkeypatch: pytest.MonkeyPatch, post: str, translated: bool
) -> None:
    searched: list[str] = []

    def google(request: httpx.Request) -> httpx.Response:
        searched.append(request.url.params["query"])
        return httpx.Response(200, json={})

    async def translation() -> str:
        return "Hot water cures corona"

    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "k")
    state = SimpleNamespace(factcheck_transport=httpx.MockTransport(google))
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    await verify._search_fact_checks(request, post, "en", translation)
    assert ("Hot water cures corona" in searched) is translated


# The messages


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("post", "asked"),
    [("Garam paani peene se corona mar jata hai", "ENGLISH"), ("Garlic cures corona", None)],
)
async def test_the_fact_check_file_gets_the_translation_of_romanised_hindi(
    post: str, asked: str | None
) -> None:
    queries: list[str] = []
    feed = SimpleNamespace(retrieve=lambda query, _k: queries.append(query) or [_hit()])
    down = httpx.MockTransport(lambda _req: httpx.Response(200, json={}))
    state = SimpleNamespace(
        feed_retriever=feed,
        factcheck_transport=down,
        news_transport=down,
        skip_link_http_check=True,
    )
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))

    async def translation() -> str:
        return "ENGLISH"

    await verify._gather_evidence(
        request=request, claims=[post], lang="en", text=post, translation=translation
    )
    assert queries == [asked or post]


def _fuse(
    stances: tuple[EvidenceStance, ...] = (),
    *,
    ai: MMVerifierOutput | None = None,
    stale: StaleImageResult = NO_OLD_PHOTO,
    **more: Any,
) -> CombinedVerdict:
    skipped = BranchResult(score=0.0, status="skipped", summary="")
    evidence = [
        EvidenceItem(
            title="t", url=f"https://a.in/{i}", publisher="p", date="d", stance=s, similarity=0.8
        )
        for i, s in enumerate(stances)
    ]
    return combine_branch_results(
        text_res=skipped,
        image_res=skipped,
        consistency_res=skipped,
        metadata_res=skipped,
        evidence=evidence,
        stale_result=stale,
        mm_output=ai,
        **more,
    )


def _ai(**changes: Any) -> MMVerifierOutput:
    fields = {"supported": "insufficient", "confidence": 0.9, "rationale": "why"}
    return MMVerifierOutput.model_validate(fields | changes)


def test_a_search_that_failed_is_not_reported_as_nothing_found() -> None:
    assert _fuse(evidence_complete=False).reason_flags == ["SEARCH_UNAVAILABLE"]
    assert _fuse().reason_flags == ["NO_SUPPORTING_SOURCES"]
    # A fact-check decided the result, so a search that failed changes nothing.
    assert _fuse(("contradicts",), evidence_complete=False).reason_flags == [
        "CONTRADICTING_SOURCES"
    ]


def test_a_rating_nobody_judged_matters_only_while_none_decided() -> None:
    both = ("contradicts", "related")
    assert _fuse(both, unjudged_rating=True).reason_flags == ["CONTRADICTING_SOURCES"]
    assert "AI_CHECK_UNAVAILABLE" in _fuse(("related",), unjudged_rating=True).reason_flags


def test_the_ai_is_not_said_to_have_compared_sources_that_were_not_there() -> None:
    assert _fuse(ai=_ai()).reason_flags == ["NO_SUPPORTING_SOURCES", "MM_LLM_NO_SOURCES"]
    assert _fuse(("related",), ai=_ai()).reason_flags == ["RELATED_FACTCHECKS", "MM_LLM_VERIFIED"]


def test_fact_checkers_who_disagree_are_reported_as_such() -> None:
    assert _fuse(("supports", "contradicts")).reason_flags == ["SOURCES_DISAGREE"]


def test_an_old_photo_stays_misleading_and_says_how_we_know() -> None:
    match = ReverseImageMatch("https://boomlive.in/x", "BOOM", "2019-08-01")
    online = StaleImageResult(True, "STALE_IMAGE", 2000, "2019-08-01", match)
    camera = StaleImageResult(True, "STALE_IMAGE", 2000, "2019-08-01", None)
    guess = _ai(supported="supported", confidence=0.95)
    before, after = _fuse(stale=online), _fuse(stale=online, ai=guess)
    assert before.band == after.band == "likely_false"
    assert after.reason_flags[0] == "STALE_IMAGE"
    own_photo = _fuse(stale=camera)
    assert own_photo.reason_flags[0] == "OLD_CAMERA_DATE" and own_photo.band == "uncertain"
    hindi = _fuse(stale=online, lang="hi").reason_details["STALE_IMAGE"]
    assert "2019-08-01" in hindi and "days" not in hindi


def test_every_reason_the_scoring_can_give_has_a_text() -> None:
    codes = ["SEARCH_UNAVAILABLE", "SOURCES_DISAGREE", "MM_LLM_NO_SOURCES", "OLD_CAMERA_DATE"]
    for lang in ("en", "hi", "mr", "ta", "bn"):
        assert [r.id for r in build_reasons(codes, lang=lang)] == [c.lower() for c in codes]


# The AI's answer


def test_the_ai_is_asked_to_answer_in_the_readers_language() -> None:
    for evidence in ([], [_hit()]):
        assert "in Tamil;" in build_grounded_prompt("post", evidence, lang="ta")


@pytest.mark.parametrize(
    "odd",
    [
        {"confidence": 95},
        {"image_assessment": None},
        {"cited_doc_ids": None},
        {"rationale": ""},
        {"fact_checks": [{"doc_id": "a", "checked": None, "effect": "refutes"}, "text", {}]},
    ],
)
def test_one_odd_field_does_not_lose_the_ais_whole_answer(odd: dict[str, Any]) -> None:
    good = {
        "claim": "c",
        "supported": "contradicted",
        "confidence": 0.95,
        "rationale": "r",
        "cited_doc_ids": ["a"],
        "image_assessment": "none",
        "fact_checks": [{"doc_id": "a", "checked": "c", "effect": "refutes"}],
    }
    out = sanitize_mm_verifier_output(json.loads(json.dumps(good | odd)), {"a"})
    assert out.supported == "contradicted" and out.confidence == 0.95
    assert out.proves == {"a": "refutes"}


@pytest.mark.parametrize(
    ("stance", "effect", "unsure", "counts"),
    [
        ("supports", "confirms", True, False),
        ("supports", None, True, False),  # the AI left the fact-check out of its answer
        ("supports", "confirms", False, True),
        ("contradicts", "refutes", True, True),
    ],
)
def test_an_ai_that_is_not_sure_cannot_make_a_post_credible(
    stance: EvidenceStance, effect: str | None, unsure: bool, counts: bool
) -> None:
    hit = _hit()
    item = EvidenceItem(
        title="t", url="https://a.in/1", publisher="p", date="d", stance=stance, similarity=0.9
    )
    proves = {hit.doc_id: effect} if effect else {}
    assert verify._rating_counts(item, hit, proves, unsure) is counts


@pytest.mark.asyncio
async def test_without_internet_the_ai_is_given_up_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def offline(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("no route", request=request)

    async def no_wait(_: float) -> None:
        return None

    monkeypatch.setattr(mm_verifier.asyncio, "sleep", no_wait)
    assert await mm_verifier._ask("http://x", {}, {}, 5, httpx.MockTransport(offline)) is None
    assert calls == 3
