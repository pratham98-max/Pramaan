"""Integration tests for Phase 0 FastAPI health and stub /v1/verify endpoints."""

from __future__ import annotations

from io import BytesIO

import httpx
import pytest
from PIL import Image

from apps.api.main import create_app


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (16, 16), color=(30, 80, 140))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_health_endpoint() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["models_loaded"] is True
    assert data["use_mm_llm"] is False


@pytest.mark.asyncio
async def test_verify_stub_credible_text_only() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/verify",
                data={"text": "Official press note confirms new metro timetable."},
            )
    assert resp.status_code == 200
    body = resp.json()
    assert body["score"] >= 80
    assert body["band"] == "credible"
    assert body["detected_lang"] == "en"
    assert body["branches"]["image"]["status"] == "skipped"
    assert len(body["reasons"]) >= 1
    assert len(body["evidence"]) >= 1


@pytest.mark.asyncio
async def test_verify_stub_stale_flood_with_image_in_marathi() -> None:
    png_bytes = _make_png_bytes()
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/verify",
                data={"text": "पुणे येथे आज मोठा flood आला आहे viral video"},
                files={"image": ("sample.png", png_bytes, "image/png")},
            )
    assert resp.status_code == 200
    body = resp.json()
    assert body["detected_lang"] == "mr"
    assert body["band"] == "likely_false"
    assert body["branches"]["image"]["status"] == "ok"
    assert body["explanations"]["stale_image_flag"] is True
    assert body["explanations"]["image_compare"] is not None


@pytest.mark.asyncio
async def test_verify_stub_uncertain_insufficient_evidence() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/verify",
                data={"text": "uncertain"},
            )
    assert resp.status_code == 200
    body = resp.json()
    assert body["insufficient_evidence"] is True
    assert body["band"] == "uncertain"
    assert body["score"] <= 59
    assert body["evidence"] == []


@pytest.mark.asyncio
async def test_verify_rejects_empty_text_and_bad_image_type() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            empty_resp = await client.post("/v1/verify", data={"text": "   "})
            bad_img_resp = await client.post(
                "/v1/verify",
                data={"text": "Valid post text here."},
                files={"image": ("bad.gif", b"GIF89a", "image/gif")},
            )
    assert empty_resp.status_code == 422
    assert bad_img_resp.status_code == 415
