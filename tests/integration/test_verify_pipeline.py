"""Phase 7 integration tests covering all 4 pipeline scenarios, DB privacy, cache, and admin."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image, ImageDraw

from apps.api.core.config import get_settings
from apps.api.core.rate_limit import SlidingWindowRateLimiter
from apps.api.db.models import VerificationRecord
from apps.api.db.session import init_db
from apps.api.evidence.retrieve import LocalCorpusRetriever
from apps.api.evidence.reverse_image import LocalPHashBackend
from apps.api.main import create_app
from ml.image.ela import compute_dhash
from retrieval.build_corpus import CorpusDoc
from retrieval.build_index import VectorIndex
from retrieval.embed import HashingDenseEmbedder


def _make_jpeg(pattern: str = "flood") -> bytes:
    img = Image.new("RGB", (48, 48), color=(40, 80, 150))
    draw = ImageDraw.Draw(img)
    if pattern == "flood":
        # Horizontal stripes produce a distinct dHash
        for y in range(0, 48, 6):
            draw.rectangle([0, y, 48, y + 2], fill=(220, 230, 240))
    else:
        # Vertical gradient / columns produce an orthogonal dHash
        for x in range(0, 48, 8):
            draw.rectangle([x, 0, x + 3, 48], fill=(240, 200, 120))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _configure_test_app(tmp_path: Path, flood_dhash: str):
    app = create_app()

    docs = [
        CorpusDoc(
            doc_id="doc-flood-mr",
            source="BOOM Live",
            url="https://www.boomlive.in/fact-check/chennai-flood-pune-false",
            lang="mr",
            title="False: Old 2021 Chennai flood image shared as Pune today",
            text=("पुणे येथे आजचा पूर म्हणून शेअर केलेला फोटो खोटा असून २०२१ मधील " "चेन्नई पुराचा आहे."),
            published_at="2024-07-18",
            label="False",
        ),
        CorpusDoc(
            doc_id="doc-metro-en",
            source="The Hindu",
            url="https://www.thehindu.com/news/cities/pune/metro-schedule-2026",
            lang="en",
            title="Official press release confirms Sunday metro timetable",
            text="Official metro authority press release confirmed Sunday commuter timetable.",
            published_at="2026-11-28",
            label="confirmed official",
        ),
    ]
    embedder = HashingDenseEmbedder()
    embs = embedder.encode([f"{d.title}. {d.text}" for d in docs])
    index = VectorIndex(embs, docs)

    def _ok_link_handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200)

    db_url = f"sqlite:///{tmp_path / 'test_pramaan.db'}"
    engine, factory = init_db(db_url)
    phash_backend = LocalPHashBackend.from_records(
        [
            {
                "dhash": flood_dhash,
                "url": "https://www.boomlive.in/fact-check/chennai-flood-image",
                "source": "BOOM Live Archive",
                "first_seen_date": "2021-11-12",
            }
        ]
    )
    return (
        app,
        engine,
        factory,
        LocalCorpusRetriever(index, embedder),
        phash_backend,
        _ok_link_handler,
    )


@pytest.mark.asyncio
async def test_four_required_pipeline_scenarios(tmp_path: Path) -> None:
    flood_img = _make_jpeg("flood")
    flood_dhash = compute_dhash(flood_img)
    credible_img = _make_jpeg("metro")

    app, engine, factory, retriever, phash_backend, link_handler = _configure_test_app(
        tmp_path, flood_dhash
    )

    try:
        async with app.router.lifespan_context(app):
            app.state.db_engine.dispose()
            app.state.db_engine = engine
            app.state.db_session_factory = factory
            app.state.retriever = retriever
            app.state.local_phash = phash_backend
            app.state.link_transport = httpx.MockTransport(link_handler)
            empty_http = httpx.MockTransport(lambda _req: httpx.Response(200, json={}))
            app.state.factcheck_transport = empty_http
            app.state.news_transport = empty_http
            app.state.gemini_transport = empty_http
            app.state.require_public_dns = False

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # 1) Marathi caption + old Chennai flood image -> STALE_IMAGE
                r1 = await client.post(
                    "/v1/verify",
                    data={
                        "text": "पुणे येथे आज मोठा पूर आला आहे आणि हा फोटो आजचा आहे.",
                        "meta": json.dumps({"claimed_date": "2026-12-01", "ui_lang": "mr"}),
                    },
                    files={"image": ("flood.jpg", flood_img, "image/jpeg")},
                )
                assert r1.status_code == 200
                b1 = r1.json()
                assert b1["detected_lang"] == "mr"
                assert b1["explanations"]["stale_image_flag"] is True
                assert b1["explanations"]["image_compare"]["first_seen_date"] == "2021-11-12"
                assert b1["explanations"]["gradcam_png_base64"]
                assert b1["band"] in {"false", "likely_false"}
                assert any(r["id"] == "stale_image" for r in b1["reasons"])
                assert len(b1["evidence"]) >= 1

                # Cached explanation endpoint
                exp_resp = await client.get(f"/v1/verify/{b1['verification_id']}/explain")
                assert exp_resp.status_code == 200
                assert exp_resp.json()["stale_image_flag"] is True

                metro_text = (
                    "Official metro authority press release confirmed Sunday commuter timetable."
                )
                metro_url = "https://www.thehindu.com/news/cities/pune/metro-schedule-2026"
                # 2) Credible news with matching image -> high score
                r2 = await client.post(
                    "/v1/verify",
                    data={
                        "text": metro_text,
                        "meta": json.dumps(
                            {
                                "source_url": metro_url,
                                "claimed_date": "2026-11-29",
                            }
                        ),
                    },
                    files={"image": ("metro.jpg", credible_img, "image/jpeg")},
                )
                assert r2.status_code == 200
                b2 = r2.json()
                assert b2["score"] >= 60
                assert b2["band"] in {"credible", "likely_credible"}
                assert b2["explanations"]["stale_image_flag"] is False
                assert any(ev["stance"] == "supports" for ev in b2["evidence"])

                # 3) Text only -> image & consistency branches skipped
                r3 = await client.post(
                    "/v1/verify",
                    data={"text": metro_text},
                )
                assert r3.status_code == 200
                b3 = r3.json()
                assert b3["branches"]["image"]["status"] == "skipped"
                assert b3["branches"]["consistency"]["status"] == "skipped"
                assert len(b3["reasons"]) >= 1

                # 4) No evidence -> Uncertain
                app.state.retriever = LocalCorpusRetriever(
                    VectorIndex(retriever._index.embeddings[:0], []),
                    retriever._embedder,
                )
                r4 = await client.post(
                    "/v1/verify",
                    data={"text": "Brand new obscure local claim with zero coverage."},
                )
                assert r4.status_code == 200
                b4 = r4.json()
                assert b4["insufficient_evidence"] is True
                assert b4["band"] == "uncertain"
                assert b4["score"] <= 59

                # Verify DB stores only salted hashes (no raw post text)
                with factory() as session:
                    rows = session.query(VerificationRecord).all()
                    assert len(rows) == 4
                    assert all(len(row.post_hash) == 64 for row in rows)

                # Feedback & Admin Review flow
                fb = await client.post(
                    "/v1/feedback",
                    json={
                        "verification_id": b1["verification_id"],
                        "user_label": "misleading",
                        "note": "Confirmed stale photo.",
                    },
                )
                assert fb.status_code == 200
                fb_id = fb.json()["feedback_id"]

                unauth = await client.get("/v1/admin/feedback")
                assert unauth.status_code == 401

                auth_headers = {"Authorization": f"Bearer {get_settings().admin_bearer_token}"}
                listed = await client.get("/v1/admin/feedback", headers=auth_headers)
                assert listed.status_code == 200
                assert any(item["id"] == fb_id for item in listed.json())

                reviewed = await client.post(
                    f"/v1/admin/feedback/{fb_id}/review",
                    headers=auth_headers,
                    json={"status": "approved", "reviewer": "reviewer-1"},
                )
                assert reviewed.status_code == 200
                assert reviewed.json()["status"] == "approved"
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rate_limiter_enforces_429() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        app.state.db_session_factory = None
        empty_http = httpx.MockTransport(lambda _req: httpx.Response(200, json={}))
        app.state.factcheck_transport = empty_http
        app.state.news_transport = empty_http
        app.state.gemini_transport = empty_http
        app.state.rate_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r1 = await client.post("/v1/verify", data={"text": "First request text"})
            r2 = await client.post("/v1/verify", data={"text": "Second request text"})
            r3 = await client.post("/v1/verify", data={"text": "Third request text"})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
