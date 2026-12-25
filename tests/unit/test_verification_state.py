"""Results come from the request itself: outages, cached copies, bad images and claim splitting."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from PIL import Image

from apps.api import main
from apps.api.branches.consistency import ConsistencyBranch
from apps.api.branches.image import ImageBranch
from apps.api.branches.text import TextBranch
from apps.api.evidence.claim_extract import extract_claims
from apps.api.evidence.live_lookup import FactCheckUnavailableError, lookup_google_factcheck
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.llm.mm_verifier import MMVerifierOutput
from apps.api.routers import verify

POST = "Drinking hot lemon water cures dengue fever completely"
REVIEW = {"url": "https://www.boomlive.in/x", "title": POST, "textualRating": "False"}
FOUND = httpx.Response(200, json={"claims": [{"text": POST, "claimReview": [REVIEW]}]})


class _Api:
    """The real app without models or network; tests change what Google and the link answer."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.state: Any = None
        self.google = 200
        self.link = 200

    async def verify(self, **meta: str) -> dict[str, Any]:
        data = {"text": POST, "meta": json.dumps(meta)}
        return (await self.client.post("/v1/verify", data=data)).json()

    async def upload(self, image: bytes, **meta: str) -> httpx.Response:
        data = {"text": POST, "meta": json.dumps(meta)}
        files = {"image": ("a.jpg", image, "image/jpeg")}
        return await self.client.post("/v1/verify", data=data, files=files)


def _jpeg(size: tuple[int, int] = (64, 64), exif: Image.Exif | None = None) -> bytes:
    buf = BytesIO()
    image = Image.linear_gradient("L").convert("RGB").resize(size)
    image.save(buf, "JPEG", exif=exif or Image.Exif())
    return buf.getvalue()


@pytest_asyncio.fixture
async def api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AsyncIterator[_Api]:
    empty_retriever = main.load_retriever(tmp_path, 0.5)
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "dummy")
    monkeypatch.setattr(main, "TextBranch", lambda **_: TextBranch(model_dir=tmp_path))
    monkeypatch.setattr(main, "ImageBranch", lambda: ImageBranch(model_dir=tmp_path))
    monkeypatch.setattr(main, "load_consistency_branch", lambda *_: ConsistencyBranch())
    monkeypatch.setattr(main, "load_retriever", lambda *_: empty_retriever)
    app = main.create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            fake = _Api(client)
            fake.state = app.state
            empty = httpx.MockTransport(lambda _: httpx.Response(200, json={}))
            app.state.db_session_factory = None
            app.state.news_transport = empty
            app.state.gemini_transport = empty
            app.state.factcheck_transport = httpx.MockTransport(
                lambda _: FOUND if fake.google == 200 else httpx.Response(fake.google)
            )
            app.state.link_transport = httpx.MockTransport(lambda _: httpx.Response(fake.link))
            app.state.require_public_dns = False
            yield fake


def _says_same_claim(evidence: list[EvidenceCandidate], same: bool | None) -> MMVerifierOutput:
    """`same`: the fact-check proves the post false, says nothing about it, or was not judged."""
    effect = "refutes" if same else "neither"
    checks = [{"doc_id": ev.doc_id, "effect": effect} for ev in evidence if same is not None]
    answer = {"claim": "c", "supported": "insufficient", "confidence": 0.0, "rationale": "r"}
    return MMVerifierOutput.model_validate(answer | {"fact_checks": checks})


@pytest.mark.asyncio
async def test_a_google_outage_is_reported_and_not_cached(api: _Api) -> None:
    api.google = 503
    down = await api.verify()
    assert down["band"] == "uncertain"
    assert down["branches"]["retrieval"]["status"] == "unavailable"

    api.google = 200
    back = await api.verify()
    assert back["band"] == "likely_false"
    assert back["branches"]["retrieval"]["status"] == "ok"
    assert (await api.verify())["verification_id"] == back["verification_id"]  # this one is cached


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [503, 429])
async def test_a_rating_whose_page_is_down_is_not_cached_as_no_evidence(
    api: _Api, status: int
) -> None:
    api.link = status
    assert (await api.verify())["branches"]["retrieval"]["status"] == "unavailable"
    api.link = 200
    assert (await api.verify())["band"] == "likely_false"


@pytest.mark.asyncio
async def test_the_source_link_is_part_of_the_cache_key(api: _Api) -> None:
    plain = await api.verify()
    linked = await api.verify(source_url="https://www.thehindu.com/news/x")
    assert plain["branches"]["metadata"]["score"] == 0.55
    assert linked["branches"]["metadata"]["score"] == 0.85


@pytest.mark.asyncio
async def test_a_failed_search_differs_from_an_empty_one() -> None:
    def google(status: int) -> httpx.MockTransport:
        return httpx.MockTransport(lambda _: httpx.Response(status, json={}))

    assert await lookup_google_factcheck(POST, api_key="k", transport=google(200)) == []
    with pytest.raises(FactCheckUnavailableError):
        await lookup_google_factcheck(POST, api_key="k", transport=google(429))


@pytest.mark.asyncio
async def test_the_same_picture_with_another_camera_date_is_checked_again(api: _Api) -> None:
    old = Image.Exif()
    old[0x0132] = "2019:03:01 10:00:00"
    first = (await api.upload(_jpeg(), claimed_date="2026-12-01")).json()
    second = (await api.upload(_jpeg(exif=old), claimed_date="2026-12-01")).json()
    assert first["explanations"]["stale_image_flag"] is False
    assert second["explanations"]["stale_image_flag"] is True


@pytest.mark.asyncio
async def test_a_damaged_or_huge_image_is_refused_not_a_crash(api: _Api) -> None:
    huge = BytesIO()
    Image.new("1", (14000, 14000)).save(huge, "PNG")
    junk = b"\x89PNG\r\n\x1a\n" + b"junk" * 50
    for image in (junk, _jpeg()[:-200], huge.getvalue()):
        assert (await api.upload(image)).status_code == 415


@pytest.mark.asyncio
async def test_a_failed_heatmap_keeps_the_result(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise ValueError("no map")

    monkeypatch.setattr(ImageBranch, "explain", broken)
    resp = await api.upload(_jpeg((1, 1)))
    assert resp.status_code == 200
    assert resp.json()["explanations"]["gradcam_png_base64"] is None


def test_claims_split_on_lines_but_not_inside_numbers() -> None:
    claim = "UNESCO has declared India's national anthem the best in the world"
    assert claim in extract_claims(f"Breaking news for my friends\n{claim}\nPlease share this post")
    price = "Petrol will cost Rs. 12.50 more from 1.4.2026 says Dr. Rao"
    assert extract_claims(price + ". Share it") == [price]
    # Claims are typed in capitals too: a line in capitals is no heading (ADR-0019).
    capitals = "HOT LEMON WATER CURES CANCER IN 7 DAYS"
    assert extract_claims(f"Good morning to all of you\n{capitals}")[0] == capitals


@pytest.mark.asyncio
async def test_a_silent_ai_check_is_shown_and_not_cached(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verify, "mm_llm_enabled", lambda: True)
    first, second = await api.verify(), await api.verify()
    assert "ai_check_unavailable" in [r["id"] for r in first["reasons"]]
    assert first["verification_id"] != second["verification_id"]


@pytest.mark.asyncio
async def test_a_crashed_model_is_logged_and_not_cached(
    api: _Api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("CUDA out of memory for " + POST)

    with monkeypatch.context() as patch:
        patch.setattr(ImageBranch, "predict", broken)
        first = (await api.upload(_jpeg())).json()
    assert first["branches"]["image"]["status"] == "unavailable"
    assert "Image" in caplog.text and "RuntimeError" in caplog.text
    assert POST not in caplog.text  # post text must never reach the log
    second = (await api.upload(_jpeg())).json()
    assert second["branches"]["image"]["status"] == "ok"


@pytest.mark.asyncio
async def test_a_broken_database_does_not_lose_the_result(
    api: _Api, caplog: pytest.LogCaptureFixture
) -> None:
    def locked() -> None:
        raise RuntimeError("database is locked")

    working, api.state.db_session_factory = api.state.db_session_factory, locked
    first = await api.verify()
    assert first["band"] == "likely_false"
    assert "not saved" in caplog.text
    api.state.db_session_factory = working
    assert (await api.verify())["verification_id"] != first["verification_id"]  # saved this time


@pytest.mark.asyncio
async def test_a_missing_google_key_is_not_reported_as_no_evidence(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "")
    assert (await api.verify())["branches"]["retrieval"]["status"] == "unavailable"
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "dummy")
    assert (await api.verify())["band"] == "likely_false"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("same_claim", "band", "stance"),
    [(False, "uncertain", "related"), (True, "likely_false", "contradicts")],
)
async def test_a_rating_of_another_claim_is_only_related(
    api: _Api, monkeypatch: pytest.MonkeyPatch, same_claim: bool, band: str, stance: str
) -> None:
    async def judged(_: str, evidence: list[EvidenceCandidate], **__: object) -> MMVerifierOutput:
        return _says_same_claim(evidence, same_claim)

    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    body = await api.verify()
    assert body["band"] == band
    assert [e["stance"] for e in body["evidence"]] == [stance]


@pytest.mark.asyncio
@pytest.mark.parametrize(("same_claim", "cached"), [(None, False), (True, True)])
async def test_a_rating_nobody_matched_to_the_post_is_not_cached(
    api: _Api, monkeypatch: pytest.MonkeyPatch, same_claim: bool | None, cached: bool
) -> None:
    """Groq's labels are dropped, so after a Gemini outage the match must be asked again."""

    async def judged(_: str, evidence: list[EvidenceCandidate], **__: object) -> MMVerifierOutput:
        return _says_same_claim(evidence, same_claim)

    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    first, second = await api.verify(), await api.verify()
    assert first["band"] == "likely_false"
    assert (first["verification_id"] == second["verification_id"]) == cached


@pytest.mark.asyncio
async def test_a_blocked_link_is_dropped_when_its_rating_is_not_used(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def other(_: str, evidence: list[EvidenceCandidate], **__: object) -> MMVerifierOutput:
        return _says_same_claim(evidence, False)

    api.link = 403
    assert len((await api.verify())["evidence"]) == 1
    monkeypatch.setattr(verify, "verify_with_mm_llm", other)
    api.state.verify_cache = None
    assert (await api.verify())["evidence"] == []


@pytest.mark.asyncio
async def test_a_crashed_index_search_is_not_cached(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("no memory")

    with monkeypatch.context() as patch:
        patch.setattr(api.state.retriever, "retrieve", broken)
        first = await api.verify()
    assert (await api.verify())["verification_id"] != first["verification_id"]


async def _verify_hindi(
    api: _Api, monkeypatch: pytest.MonkeyPatch, same: bool | None, english: str | None = POST
) -> dict[str, Any]:
    """A Hindi post whose fact-check Google only finds in English. `same` is Gemini's label."""

    async def translated(*_: object, **__: object) -> str:
        if english is None:
            raise TimeoutError
        return english

    async def judged(_: str, evidence: list[EvidenceCandidate], **__: object) -> MMVerifierOutput:
        return _says_same_claim(evidence, same)

    nothing = httpx.Response(200, json={})
    api.state.factcheck_transport = httpx.MockTransport(
        lambda req: FOUND if "lemon" in str(req.url) else nothing
    )
    monkeypatch.setattr(verify, "claim_in_english", translated)
    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    post = {"text": "गर्म नींबू पानी पीने से डेंगू बुखार पूरी तरह ठीक हो जाता है"}
    return (await api.client.post("/v1/verify", data=post)).json()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("same", "band", "stance"),
    [
        (True, "likely_false", "contradicts"),
        (False, "uncertain", "related"),
        (None, "uncertain", "related"),  # a translation may say something else: no label, no rating
    ],
)
async def test_an_english_fact_check_counts_for_a_hindi_post_once_gemini_matched_it(
    api: _Api, monkeypatch: pytest.MonkeyPatch, same: bool | None, band: str, stance: str
) -> None:
    body = await _verify_hindi(api, monkeypatch, same)
    assert body["band"] == band
    assert [e["stance"] for e in body["evidence"]] == [stance]


@pytest.mark.asyncio
async def test_english_is_searched_even_when_the_post_language_found_a_rating(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The Hindi search finds a rating Gemini rejects; only the English search finds the right one.
    other = {
        "url": "https://www.boomlive.in/hindi-other",
        "title": "मच्छर",
        "textualRating": "False",
    }
    claim = "गर्म नींबू पानी पीने से डेंगू बुखार पूरी तरह ठीक हो जाता है, वीडियो पुराना है"
    hindi = {"claims": [{"text": claim, "claimReview": [other]}]}

    async def translated(*_: object, **__: object) -> str:
        return POST

    async def judged(_: str, evidence: list[EvidenceCandidate], **__: object) -> MMVerifierOutput:
        checks = [
            {"doc_id": ev.doc_id, "effect": "refutes" if ev.url.endswith("/x") else "neither"}
            for ev in evidence
        ]
        answer = {"claim": "c", "supported": "insufficient", "confidence": 0.0, "rationale": "r"}
        return MMVerifierOutput.model_validate(answer | {"fact_checks": checks})

    api.state.factcheck_transport = httpx.MockTransport(
        lambda req: FOUND if "lemon" in str(req.url) else httpx.Response(200, json=hindi)
    )
    monkeypatch.setattr(verify, "claim_in_english", translated)
    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    post = {"text": "गर्म नींबू पानी पीने से डेंगू बुखार पूरी तरह ठीक हो जाता है"}
    body = (await api.client.post("/v1/verify", data=post)).json()
    assert body["band"] == "likely_false"
    assert "https://www.boomlive.in/x" in [e["url"] for e in body["evidence"]]

    async def down(*_: object, **__: object) -> str:
        raise TimeoutError

    # A failed translation costs nothing the post's own search found: still complete, still cached.
    monkeypatch.setattr(verify, "claim_in_english", down)
    post["text"] += "!"
    first = (await api.client.post("/v1/verify", data=post)).json()
    again = (await api.client.post("/v1/verify", data=post)).json()
    assert first["branches"]["retrieval"]["status"] == "ok"
    assert again["verification_id"] == first["verification_id"]


@pytest.mark.asyncio
async def test_a_failed_translation_is_not_cached(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    down = await _verify_hindi(api, monkeypatch, True, english=None)
    assert (down["band"], down["evidence"]) == ("uncertain", [])
    assert (await _verify_hindi(api, monkeypatch, True))["band"] == "likely_false"


@pytest.mark.asyncio
async def test_an_english_post_is_not_translated(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def never(*_: object, **__: object) -> str:
        raise AssertionError("translated an English post")

    monkeypatch.setattr(verify, "claim_in_english", never)
    api.state.factcheck_transport = httpx.MockTransport(lambda _: httpx.Response(200, json={}))
    assert (await api.verify())["branches"]["retrieval"]["status"] == "ok"
