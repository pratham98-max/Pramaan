"""Integration tests for FastAPI health, upload validation, and empty-corpus gate."""

from __future__ import annotations

from io import BytesIO

import httpx
import numpy as np
import pytest
from PIL import Image

from apps.api.evidence.retrieve import LocalCorpusRetriever
from apps.api.main import create_app
from retrieval.build_index import VectorIndex
from retrieval.embed import HashingDenseEmbedder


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
async def test_verify_empty_corpus_returns_uncertain() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        app.state.db_session_factory = None
        embedder = HashingDenseEmbedder()
        app.state.retriever = LocalCorpusRetriever(
            VectorIndex(np.zeros((0, embedder.dim), dtype=np.float32), []),
            embedder,
        )
        empty_http = httpx.MockTransport(lambda _req: httpx.Response(200, json={}))
        app.state.factcheck_transport = empty_http
        app.state.news_transport = empty_http
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/verify",
                data={"text": "Unverified claim with no matching sources in corpus."},
            )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_stub"] is False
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
