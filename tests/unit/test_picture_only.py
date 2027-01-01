"""A post that is only a picture: its words are read and checked, and its first date is told."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from io import BytesIO
from typing import Any

import httpx
import numpy as np
import pytest
from PIL import Image

from apps.api.evidence.reverse_image import LocalPHashBackend, evaluate_stale_image
from apps.api.explain.reasons import build_reasons
from apps.api.llm.mm_verifier import (
    MMVerifierOutput,
    NoAnswerError,
    read_image_text,
)
from apps.api.routers import verify
from ml.image.ela import compute_dhash
from tests.unit import test_verification_state as base

api = base.api  # the real app without models or network
_Api = base._Api
_jpeg = base._jpeg

CLAIM = "Drinking hot lemon water cures dengue fever completely"
LINES = "BREAKING NEWS\n5G towers spread the virus"
SEEN = {"url": "https://www.boomlive.in/flood", "source": "BOOM", "first_seen_date": "2019-08-05"}


def _photo() -> bytes:
    """A picture with enough detail to be looked up; a plain one is not."""
    out = BytesIO()
    pixels = np.random.default_rng(0).integers(0, 255, (9, 9, 3), dtype=np.uint8)
    Image.fromarray(pixels).resize((90, 90), Image.Resampling.NEAREST).save(out, "JPEG")
    return out.getvalue()


async def _check(api: _Api, text: str = "", **meta: str) -> httpx.Response:
    data = {"text": text, "meta": json.dumps(meta)}
    files = {"image": ("a.jpg", _photo(), "image/jpeg")}
    return await api.client.post("/v1/verify", data=data, files=files)


def _reads(monkeypatch: pytest.MonkeyPatch, words: str | None) -> list[bytes]:
    """The AI finds `words` in the picture; None: it does not answer. Returns what it was sent."""
    sent: list[bytes] = []

    async def read(image: bytes, **_: Any) -> str:
        sent.append(image)
        if words is None:
            raise NoAnswerError("busy")
        return words

    monkeypatch.setattr(verify, "read_image_text", read)
    return sent


def _judges(monkeypatch: pytest.MonkeyPatch, **answer: Any) -> list[str]:
    """What the AI verifier says about the post; returns the texts it was asked about."""
    asked: list[str] = []

    async def judged(text: str, *_: Any, **__: Any) -> MMVerifierOutput:
        asked.append(text)
        basis = {"supported": "insufficient", "confidence": 0.5, "rationale": "Nothing found."}
        return MMVerifierOutput.model_validate(basis | answer)

    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    return asked


@pytest.mark.asyncio
async def test_the_words_in_a_picture_are_checked_like_a_typed_post(
    api: _Api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    sent = _reads(monkeypatch, f"  {CLAIM}  ")
    asked = _judges(monkeypatch, supported="contradicted")
    body = (await _check(api)).json()
    assert body["image_text"] == CLAIM and asked == [CLAIM]
    assert body["band"] == "likely_false"
    assert [e["stance"] for e in body["evidence"]] == ["contradicts"]
    assert body["branches"]["consistency"]["status"] == "skipped"  # its own words are no caption
    assert b"Exif" not in sent[0] and sent[0].startswith(b"\x89PNG")  # no camera data leaves
    ours = [r.getMessage() for r in caplog.records if r.name.startswith(("apps", "pramaan"))]
    assert ours and not any(CLAIM in line for line in ours)  # a post is never logged


@pytest.mark.asyncio
async def test_a_hindi_poster_is_searched_and_answered_in_hindi(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    _reads(monkeypatch, "गरम नींबू पानी पीने से कैंसर ठीक हो जाता है। " * 200)
    body = (await _check(api)).json()
    assert body["detected_lang"] == "hi"
    assert re.search("[ऀ-ॿ]", body["reasons"][0]["text"])
    assert len(body["image_text"]) <= 5000  # as for typed text


@pytest.mark.asyncio
async def test_a_typed_post_is_not_replaced_by_the_words_in_its_picture(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent = _reads(monkeypatch, "Something else entirely")
    body = (await _check(api, text=CLAIM)).json()
    assert sent == [] and body["image_text"] is None
    assert body["band"] == "likely_false"


@pytest.mark.asyncio
async def test_a_picture_is_never_called_a_mismatch_of_its_own_words(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.google = 404
    _reads(monkeypatch, "The Pune metro line opens on Monday")
    _judges(monkeypatch, image_matches_caption=False, caption_finding="The picture shows text.")
    body = (await _check(api)).json()
    assert "low_clip_sim" not in [r["id"] for r in body["reasons"]]
    assert body["band"] == "uncertain"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("words", "reason", "kept"),
    [("", "no_text_in_image", True), (None, "image_text_not_read", False)],
)
async def test_without_words_only_the_picture_is_checked_and_it_says_so(
    api: _Api,
    monkeypatch: pytest.MonkeyPatch,
    words: str | None,
    reason: str,
    kept: bool,
) -> None:
    async def no_search(**_: Any) -> None:
        raise AssertionError("there is nothing to search for")

    monkeypatch.setattr(verify, "_gather_evidence", no_search)
    _reads(monkeypatch, words)
    _judges(monkeypatch)
    body = (await _check(api)).json()
    reasons = [r["id"] for r in body["reasons"]]
    assert reasons[0] == reason
    assert not {"no_supporting_sources", "search_unavailable", "mm_llm_no_sources"} & set(reasons)
    assert body["band"] == "uncertain" and body["branches"]["image"]["status"] == "ok"
    assert body["branches"]["retrieval"]["status"] == "skipped"
    # A picture that could not be read is tried again; a photo without words is not.
    again = (await _check(api)).json()
    assert (again["verification_id"] == body["verification_id"]) is kept


@pytest.mark.asyncio
async def test_a_picture_made_with_ai_is_reported_without_any_words(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    _reads(monkeypatch, "")
    _judges(monkeypatch, image_assessment="ai_generated", image_finding="Melted fingers.")
    body = (await _check(api)).json()
    assert body["band"] == "uncertain"  # nothing was claimed, and only a fact-checker decides
    assert "ai_image" in [r["id"] for r in body["reasons"]]


@pytest.mark.asyncio
async def test_a_request_with_neither_words_nor_picture_is_refused(
    api: _Api,
) -> None:
    for data in ({}, {"text": "  "}):
        assert (await api.client.post("/v1/verify", data=data)).status_code == 422
    # The popup answers 415 with "attach a JPEG, PNG or WebP image"; 422 only says "retry".
    link = {"text": "", "image_url": "http://127.0.0.1/a.jpg"}
    assert (await api.client.post("/v1/verify", data=link)).status_code == 415


@pytest.mark.asyncio
async def test_reading_a_picture_answers_in_every_form_the_ai_uses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setattr("apps.api.llm.mm_verifier.get_settings", lambda: _Settings())

    def says(text: str) -> httpx.MockTransport:
        reply = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return httpx.MockTransport(lambda _: httpx.Response(200, json=reply))

    for answer, words in (
        ('{"sentences": ["BREAKING NEWS", "5G towers spread\\nthe virus"]}', LINES),
        ('{"sentences": "BREAKING NEWS\\n 5G towers spread the virus"}', LINES),
        ('{"sentences": ["लहसुन खाने से", ""]}', "लहसुन खाने से"),
        ('{"sentences": []}', ""),
        ('{"sentences": null}', ""),
        ('{"sentences": ["half an\\ud83d emoji", null, {"text": "x"}]}', "half an emoji"),
    ):
        assert await read_image_text(_jpeg(), transport=says(answer)) == words
    with pytest.raises(NoAnswerError):  # never a made-up "None"
        await read_image_text(_jpeg(), transport=says('{"sentences": [null]}'))
    with pytest.raises(NoAnswerError):  # a bad key, or no answer in time
        refused = httpx.MockTransport(lambda _: httpx.Response(400))
        await read_image_text(_jpeg(), transport=refused)


@pytest.mark.asyncio
async def test_a_request_that_is_never_answered_is_sent_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setattr("apps.api.llm.mm_verifier.get_settings", lambda: _Settings())
    monkeypatch.setattr("apps.api.llm.mm_verifier.READ_TRY_SECONDS", 0.1)
    calls = 0

    async def hangs_once(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(30)
        text = '{"sentences": ["5G towers spread the virus"]}'
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    words = await read_image_text(_jpeg(), transport=httpx.MockTransport(hangs_once))
    assert words == "5G towers spread the virus" and calls == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(("switched_on", "key"), [(False, "dummy"), (True, "")])
async def test_no_picture_leaves_when_the_ai_is_switched_off(
    monkeypatch: pytest.MonkeyPatch, switched_on: bool, key: str
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", key)
    monkeypatch.setattr(_Settings, "use_mm_llm", switched_on)
    monkeypatch.setattr("apps.api.llm.mm_verifier.get_settings", lambda: _Settings())
    sent: list[httpx.Request] = []
    transport = httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(400))
    with pytest.raises(NoAnswerError):
        await read_image_text(_jpeg(), transport=transport)
    assert sent == []


@pytest.mark.asyncio
async def test_a_picture_without_a_caption_needs_no_answer_about_the_caption(
    api: _Api,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr("apps.api.llm.mm_verifier.get_settings", lambda: _Settings())
    answer = {
        "supported": "insufficient",
        "confidence": 0.5,
        "rationale": "No claim.",
        "image_assessment": "ai_generated",
        "image_matches_caption": None,
    }
    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}
    api.state.gemini_transport = httpx.MockTransport(lambda _: httpx.Response(200, json=reply))
    for words in ("", CLAIM):  # a photo, and a poster whose words were read
        _reads(monkeypatch, words)
        api.state.verify_cache.clear()
        ids = [r["id"] for r in (await _check(api)).json()["reasons"]]
        assert "ai_image" in ids and "ai_check_unavailable" not in ids
    typed = [r["id"] for r in (await _check(api, text=CLAIM)).json()["reasons"]]
    assert "ai_image" not in typed  # with a caption, half an answer is not used

    answer.pop("image_assessment")  # the AI did not look at the picture at all
    reply["candidates"][0]["content"]["parts"][0]["text"] = json.dumps(answer)
    _reads(monkeypatch, "")
    api.state.verify_cache.clear()
    ids = [r["id"] for r in (await _check(api)).json()["reasons"]]
    assert "ai_check_unavailable" in ids


class _Settings:
    use_mm_llm = True
    models_config: dict[str, Any] = {}


@pytest.mark.asyncio
async def test_an_old_photo_without_a_post_date_is_told_but_not_scored(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.google = 404
    _judges(monkeypatch)
    unknown = (await _check(api, text="Heavy rain in Pune since this morning")).json()
    api.state.verify_cache.clear()
    seen = {"dhash": compute_dhash(_photo())} | SEEN
    api.state.local_phash = LocalPHashBackend.from_records([seen])

    told = (await _check(api, text="Heavy rain in Pune since this morning")).json()
    reason = next(r for r in told["reasons"] if r["id"] == "photo_seen_before")
    assert "2019-08-05" in reason["text"] and reason["detail"]
    assert told["explanations"]["image_compare"]["earlier_url"] == SEEN["url"]
    assert not told["explanations"]["stale_image_flag"]
    assert told["score"] == unknown["score"]  # an old photo alone is not misinformation

    dated = (await _check(api, text="Heavy rain", claimed_date="2026-12-20")).json()
    ids = [r["id"] for r in dated["reasons"]]
    assert "stale_image" in ids and "photo_seen_before" not in ids


def test_the_first_time_online_counts_even_when_the_camera_date_is_older() -> None:
    match = verify.ReverseImageMatch(**SEEN)
    undated = evaluate_stale_image(claimed_date=None, exif_date="2015-01-01", matches=[match])
    assert undated.earliest_match == match and not undated.stale_image_flag
    dated = evaluate_stale_image(claimed_date="2026-01-01", exif_date="2015-01-01", matches=[match])
    assert (
        dated.earliest_match == match and dated.stale_image_flag
    )  # the camera's clock proves less
    # Posted days after the first copy online: only the camera's date is old.
    new = evaluate_stale_image(claimed_date="2019-08-09", exif_date="2015-01-01", matches=[match])
    assert new.earliest_match is None and new.stale_image_flag


def test_the_new_reasons_exist_in_all_five_languages() -> None:
    for code in ("PHOTO_SEEN_BEFORE", "NO_TEXT_IN_IMAGE", "IMAGE_TEXT_NOT_READ"):
        texts = {
            build_reasons([code], lang=lang, photo_date="2019-08-05")[0].text
            for lang in ("en", "hi", "mr", "ta", "bn")
        }
        assert len(texts) == 5
        assert all("{" not in t for t in texts)
        assert all("2019-08-05" in t for t in texts) is (code == "PHOTO_SEEN_BEFORE")
