"""The Gemini image check: it retries, reports silence, and judges image and news separately."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from apps.api.branches.base import BranchResult
from apps.api.evidence.link_check import is_allowlisted_url
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.reverse_image import (
    LocalPHashBackend,
    ReverseImageMatch,
    StaleImageResult,
)
from apps.api.explain.reasons import REASON_TEMPLATES, build_reasons
from apps.api.fusion.early import CombinedVerdict, combine_branch_results
from apps.api.llm import mm_verifier
from apps.api.llm.mm_verifier import (
    MMVerifierOutput,
    build_grounded_prompt,
    sanitize_mm_verifier_output,
    verify_with_mm_llm,
)
from apps.api.schemas.verify import EvidenceItem
from retrieval.image_index import AI_IMAGES

ANSWER = {
    "claim": "c",
    "supported": "supported",
    "confidence": 0.95,
    "rationale": "Snopes confirms it.",
    "image_assessment": "ai_generated",
    "image_finding": "Warped hands.",
    "image_matches_caption": False,
    "caption_finding": "Shows windmills.",
}


def _fuse(
    stances: list[str],
    mm: MMVerifierOutput | None = None,
    mm_failed: bool = False,
    stale: bool = False,
    camera_date: bool = False,
) -> CombinedVerdict:
    match = ReverseImageMatch("https://boomlive.in/x", "BOOM", "2019-08-01") if stale else None
    ok = BranchResult(score=0.6, status="ok", summary="s")
    return combine_branch_results(
        text_res=ok,
        image_res=ok,
        consistency_res=ok,
        metadata_res=ok,
        evidence=[
            EvidenceItem(
                title="t",
                url="https://www.snopes.com/x",
                publisher="Snopes",
                date="2024-01-01",
                stance=s,
                similarity=0.8,
            )
            for s in stances
        ],
        stale_result=StaleImageResult(stale or camera_date, None, None, None, match),
        mm_output=mm,
        mm_failed=mm_failed,
    )


def _candidate(doc_id: str, rating: str | None) -> EvidenceCandidate:
    return EvidenceCandidate(
        doc_id=doc_id,
        title="t",
        url="https://www.snopes.com/x",
        publisher="Snopes",
        date="2024-01-01",
        snippet="The video shows the landing",
        similarity=0.8,
        source_type="factcheck_api" if rating else "news_api",
        verdict_hint=rating,
    )


async def _ask(handler: Callable[[httpx.Request], httpx.Response]) -> MMVerifierOutput | None:
    return await verify_with_mm_llm(
        "post",
        [],
        image_bytes=b"x",
        use_mm_llm=True,
        api_key="dummy",
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.asyncio
async def test_a_busy_gemini_is_asked_again_but_a_bad_key_is_not() -> None:
    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(ANSWER)}]}}]}
    codes = [503, 503, 200]
    seen: list[str] = []

    def busy(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(codes[len(seen) - 1], json=reply)

    out = await _ask(busy)
    assert out is not None and out.image_assessment == "ai_generated"
    assert out.image_matches_caption is False and len(seen) == 3
    assert "dummy" not in seen[0]  # the key must not be in a URL that can be logged

    calls: list[int] = []

    def refused(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(403)

    assert await _ask(refused) is None and len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("gemini", ["busy", "refused", "bad json"])
async def test_groq_answers_when_gemini_does_not(
    monkeypatch: pytest.MonkeyPatch, gemini: str
) -> None:
    monkeypatch.setattr(mm_verifier, "TOTAL_SECONDS", 1.5)
    image = BytesIO()
    Image.new("RGB", (3000, 1500), "red").save(image, "PNG")
    asked: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.groq.com":
            bad = {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}
            return httpx.Response({"busy": 503, "refused": 403}.get(gemini, 200), json=bad)
        asked.append(request)
        check = {"doc_id": "live-1", "effect": "neither"}  # a post can talk Groq into this
        faked = {**ANSWER, "answered_by": "someone else", "fact_checks": [check]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(faked)}}]})

    out = await verify_with_mm_llm(
        "post",
        [_candidate("live-1", "False")],
        image_bytes=image.getvalue(),
        use_mm_llm=True,
        api_key="dummy",
        groq_api_key="groq-dummy",
        transport=httpx.MockTransport(handler),
    )
    assert out is not None and out.image_assessment == "ai_generated"
    assert out.answered_by == "qwen/qwen3.8-27b" and out.proves == {}
    assert asked[0].headers["authorization"] == "Bearer groq-dummy"
    url = json.loads(asked[0].content)["messages"][0]["content"][1]["image_url"]["url"]
    with Image.open(BytesIO(base64.b64decode(url.split(",")[1]))) as sent:
        assert sent.size == (1024, 512)
    assert "(Checked by qwen/qwen3.8-27b)" in _fuse([], out).reason_details["MM_LLM_NO_SOURCES"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("delay", "asks"), [("0.2s", 2), ("45s", 1)])
async def test_a_rate_limit_is_waited_out_or_given_up(delay: str, asks: int) -> None:
    times: list[float] = []

    def limited(_: httpx.Request) -> httpx.Response:
        times.append(time.monotonic())
        if len(times) == 1:
            return httpx.Response(429, json={"error": {"details": [{"retryDelay": delay}]}})
        reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(ANSWER)}]}}]}
        return httpx.Response(200, json=reply)

    start = time.monotonic()
    out = await _ask(limited)
    assert len(times) == asks and (out is not None) == (asks == 2)
    assert time.monotonic() - start < 5  # a limit longer than our time is not waited for
    if asks == 2:
        assert times[1] - times[0] >= 0.15  # Windows timers tick every 16 ms


@pytest.mark.parametrize("seen", ["authentic", "unclear", "ai_generated", "none"])
def test_a_clean_ai_check_is_not_shown_as_proof(seen: str) -> None:
    mm = MMVerifierOutput.model_validate({**ANSWER, "image_assessment": seen})
    assert ("NO_AI_SIGNS" in _fuse([], mm).reason_flags) == (seen == "authentic")
    assert ("AI_CHECK_UNCLEAR" in _fuse([], mm).reason_flags) == (seen == "unclear")
    for code in ("NO_AI_SIGNS", "AI_CHECK_UNCLEAR"):
        text = REASON_TEMPLATES[code].messages
        assert set(text) == {"en", "mr", "hi", "ta", "bn"} and max(map(len, text.values())) <= 160


@pytest.mark.asyncio
async def test_only_gemini_may_call_an_image_edited() -> None:
    text = json.dumps({**ANSWER, "image_assessment": "manipulated", "image_finding": "A collage."})

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    async def ask(gemini: str, groq: str) -> MMVerifierOutput | None:
        image = BytesIO()
        Image.new("RGB", (8, 8)).save(image, "JPEG")
        return await verify_with_mm_llm(
            "post",
            [],
            image_bytes=image.getvalue(),
            use_mm_llm=True,
            api_key=gemini,
            groq_api_key=groq,
            transport=httpx.MockTransport(handler),
        )

    by_groq, by_gemini = await ask("", "k"), await ask("k", "")
    assert by_groq is not None and by_gemini is not None
    assert (by_groq.image_assessment, by_groq.image_finding) == ("unclear", None)
    assert by_groq.rationale == ""  # its text may repeat the judgment we ignore
    assert by_gemini.image_assessment == "manipulated"


@pytest.mark.asyncio
async def test_groq_is_not_asked_when_gemini_answers() -> None:
    hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(ANSWER)}]}}]}
        return httpx.Response(200, json={**reply, "modelVersion": "gemini-really-used"})

    out = await verify_with_mm_llm(
        "post",
        [],
        use_mm_llm=True,
        api_key="dummy",
        groq_api_key="groq-dummy",
        transport=httpx.MockTransport(handler),
    )
    assert out is not None and out.answered_by == "gemini-really-used"
    assert hosts == ["generativelanguage.googleapis.com"]


@pytest.mark.asyncio
async def test_a_busy_gemini_is_asked_again_before_groq(monkeypatch: pytest.MonkeyPatch) -> None:
    # Google's 503 "high demand" usually clears on a later try: measured 10 of 10 within 20 s.
    monkeypatch.setattr(mm_verifier, "TOTAL_SECONDS", 3.0)
    gemini_calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(ANSWER)}}]}
            )
        gemini_calls.append(1)
        if len(gemini_calls) == 1:
            return httpx.Response(503)
        parts = [{"text": json.dumps(ANSWER)}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})

    out = await verify_with_mm_llm(
        "post",
        [_candidate("live-1", "False")],
        use_mm_llm=True,
        api_key="dummy",
        groq_api_key="groq-dummy",
        transport=httpx.MockTransport(handler),
    )
    assert out is not None and out.answered_by != "qwen/qwen3.8-27b"
    assert len(gemini_calls) == 2


@pytest.mark.asyncio
async def test_a_silent_gemini_stops_at_the_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mm_verifier, "TOTAL_SECONDS", 0.2)
    assert await _ask(lambda _: httpx.Response(503)) is None


def test_real_news_with_an_ai_image_says_both_and_is_not_called_misleading() -> None:
    out = _fuse(["supports"], MMVerifierOutput(**ANSWER))
    assert out.band == "uncertain" and out.insufficient_evidence is False
    assert out.reason_flags[:3] == ["REAL_NEWS_FAKE_IMAGE", "AI_IMAGE", "LOW_CLIP_SIM"]
    assert out.reason_details["AI_IMAGE"] == "Warped hands."
    assert out.reason_details["LOW_CLIP_SIM"] == "Shows windmills."
    assert "MM_LLM_DISAGREEMENT" not in out.reason_flags


def test_fake_news_with_an_ai_image_stays_misleading() -> None:
    fake = MMVerifierOutput(**{**ANSWER, "supported": "contradicted"})
    out = _fuse(["contradicts"], fake)
    assert out.score <= 30
    assert out.reason_flags[:2] == ["CONTRADICTING_SOURCES", "AI_IMAGE"]


def test_no_answer_is_shown_to_the_user() -> None:
    out = _fuse(["supports"], mm_failed=True)
    assert "AI_CHECK_UNAVAILABLE" in out.reason_flags
    assert "AI_CHECK_UNAVAILABLE" not in _fuse(["supports"]).reason_flags


@pytest.mark.parametrize("code", ["AI_IMAGE", "REAL_NEWS_FAKE_IMAGE", "AI_CHECK_UNAVAILABLE"])
def test_the_new_reasons_exist_in_every_language(code: str) -> None:
    assert set(REASON_TEMPLATES[code].messages) == {"en", "mr", "hi", "ta", "bn"}
    for lang, text in REASON_TEMPLATES[code].messages.items():
        assert build_reasons([code], lang=lang)[0].text == text


def test_every_listed_ai_image_is_usable() -> None:
    lines = Path(AI_IMAGES).read_text("utf-8").splitlines()
    assert len(LocalPHashBackend(Path(AI_IMAGES)).entries) == len(lines) > 0
    assert all(is_allowlisted_url(json.loads(line)["url"]) for line in lines)


def _says(supported: str, confidence: float = 0.95) -> MMVerifierOutput:
    return MMVerifierOutput(claim="c", supported=supported, confidence=confidence, rationale="r")


def test_the_ai_cannot_overrule_a_fact_checker() -> None:
    false, true = _fuse(["contradicts"]), _fuse(["supports"])
    for verdict, said in ((false, _says("supported")), (true, _says("contradicted"))):
        stance = "contradicts" if verdict is false else "supports"
        with_ai = _fuse([stance], said)
        assert with_ai.band == verdict.band and with_ai.insufficient_evidence is False
        assert "MM_LLM_DISAGREEMENT" in with_ai.reason_flags  # still said, just not obeyed
    # Being unsure is not a reason to drop a rating; only a rating about another claim is dropped.
    assert _fuse(["contradicts"], _says("insufficient", 1.0)).band == false.band


def test_an_old_photo_does_not_make_confirmed_news_false() -> None:
    confirmed = _fuse(["supports"], stale=True)
    assert confirmed.band == "uncertain" and confirmed.score <= 50
    assert {"STALE_IMAGE", "SUPPORTING_SOURCES"} <= set(confirmed.reason_flags)
    assert _fuse([], stale=True).score <= 28
    assert _fuse(["supports", "contradicts"], stale=True).score <= 28


@pytest.mark.parametrize("stances", [[], ["related"], ["supports"], ["contradicts"]])
def test_a_camera_date_is_told_but_never_scored(stances: list[str]) -> None:
    # A photo from the phone, posted two months later with a true caption, was "misleading".
    with_date, without = _fuse(stances, camera_date=True), _fuse(stances)
    assert (with_date.score, with_date.band) == (without.score, without.band)
    assert with_date.reason_flags[0] == "OLD_CAMERA_DATE"
    assert set(without.reason_flags) <= set(with_date.reason_flags)


def test_the_ai_view_of_a_picture_alone_does_not_make_a_post_misleading() -> None:
    for assessment, reason in (("ai_generated", "AI_IMAGE"), ("manipulated", "IMAGE_MANIPULATION")):
        out = _fuse([], MMVerifierOutput(**{**ANSWER, "image_assessment": assessment}))
        assert out.band == "uncertain" and out.insufficient_evidence is True
        assert reason in out.reason_flags


@pytest.mark.asyncio
async def test_a_long_ai_answer_is_shortened_not_thrown_away() -> None:
    link = "www.a.in "  # its replacement is longer, so the text grows after the links are removed
    long = ANSWER | {"claim": link * 80, "rationale": link * 130, "image_finding": "w " * 500}
    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(long)}]}}]}
    out = await _ask(lambda _: httpx.Response(200, json=reply))
    assert out is not None and out.supported == "supported"
    assert len(out.claim) <= 300 and len(out.rationale) <= 600
    assert len(out.image_finding or "") <= 400 and "www." not in out.rationale


def test_the_ai_is_asked_about_each_rated_fact_check() -> None:
    rated, news = _candidate("live-1", "False"), _candidate("live-2", None)
    prompt = build_grounded_prompt("The rover landed", [rated, news])
    assert '"fact_checks"' in prompt and prompt.count('"rating":') == 1
    assert '"fact_checks"' not in build_grounded_prompt("The rover landed", [news])

    checks = [
        {"doc_id": "live-1", "checked": "a video", "effect": "not sure"},
        {"doc_id": "made-up", "checked": "x", "effect": "refutes"},
    ]
    reply = ANSWER | {"fact_checks": checks}
    assert sanitize_mm_verifier_output(reply, {"live-1", "live-2"}).proves == {"live-1": "neither"}
    assert sanitize_mm_verifier_output(dict(ANSWER), {"live-1"}).proves == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("image", [b"img", None])
async def test_an_answer_without_the_caption_check_is_only_used_without_an_image(
    image: bytes | None,
) -> None:
    text = json.dumps({**ANSWER, "image_matches_caption": None})
    reply = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    out = await verify_with_mm_llm(
        "post",
        [],
        image_bytes=image,
        use_mm_llm=True,
        api_key="dummy",
        groq_api_key="",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=reply)),
    )
    assert (out is None) == (image is not None)


@pytest.mark.asyncio
async def test_a_claim_is_put_into_english_only_when_gemini_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply = {
        "candidates": [{"content": {"parts": [{"text": '{"english": "Garlic cures dengue"}'}]}}]
    }
    google = httpx.MockTransport(lambda _: httpx.Response(200, json=reply))
    broken = httpx.MockTransport(lambda _: httpx.Response(400))
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert await mm_verifier.claim_in_english("लहसुन", transport=google) == ""
    monkeypatch.setattr(mm_verifier.get_settings(), "use_mm_llm", True)
    assert await mm_verifier.claim_in_english("लहसुन", transport=google) == "Garlic cures dengue"
    with pytest.raises(mm_verifier.NoAnswerError):
        await mm_verifier.claim_in_english("लहसुन", transport=broken)
    calls: list[int] = []

    def busy_once(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json=reply)

    busy = httpx.MockTransport(busy_once)  # Google's "high demand" usually clears on a later try
    assert await mm_verifier.claim_in_english("लहसुन", transport=busy) == "Garlic cures dengue"

    async def silent_once(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 3:
            await asyncio.sleep(30)  # Google sometimes never answers a request
        return httpx.Response(200, json=reply)

    monkeypatch.setattr(mm_verifier, "TRANSLATE_TRY_SECONDS", 0.2)
    monkeypatch.setattr(mm_verifier, "TRANSLATE_SECONDS", 2.0)
    silent = httpx.MockTransport(silent_once)
    assert await mm_verifier.claim_in_english("लहसुन", transport=silent) == "Garlic cures dengue"


@pytest.mark.asyncio
async def test_gemini_gets_a_smaller_copy_of_a_large_photo() -> None:
    noise = Image.effect_noise((2400, 1800), 90)
    large = BytesIO()
    noise.save(large, "PNG")
    sizes: list[tuple[int, int]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent = json.loads(request.content)["contents"][0]["parts"][1]["inline_data"]
        assert sent["mime_type"] == "image/jpeg"
        sizes.append(Image.open(BytesIO(base64.b64decode(sent["data"]))).size)
        part = {"text": json.dumps(ANSWER)}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [part]}}]})

    await verify_with_mm_llm(
        "post",
        [],
        image_bytes=large.getvalue(),
        image_mime_type="image/png",
        use_mm_llm=True,
        api_key="dummy",
        groq_api_key="",
        transport=httpx.MockTransport(handler),
    )
    assert sizes == [(1536, 1152)]
