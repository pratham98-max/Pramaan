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
async def test_a_rating_whose_page_is_down_is_not_cached_as_no_evidence(api: _Api) -> None:
    api.link = 503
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

    api.state.db_session_factory = locked
    assert (await api.verify())["band"] == "likely_false"
    assert "not saved" in caplog.text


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
        check = {"doc_id": evidence[0].doc_id, "checked": "x", "same_claim": same_claim}
        return MMVerifierOutput.model_validate(
            {"claim": "c", "supported": "insufficient", "confidence": 0.0, "rationale": "r"}
            | {"fact_checks": [check]}
        )

    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    body = await api.verify()
    assert body["band"] == band
    assert [e["stance"] for e in body["evidence"]] == [stance]
