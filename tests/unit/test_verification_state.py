"""A failed fact-check search is reported, and never cached as "no evidence found"."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio

from apps.api import main
from apps.api.branches.consistency import ConsistencyBranch
from apps.api.branches.image import ImageBranch
from apps.api.branches.text import TextBranch
from apps.api.evidence.live_lookup import FactCheckUnavailableError, lookup_google_factcheck

POST = "Drinking hot lemon water cures dengue fever completely"
REVIEW = {"url": "https://www.boomlive.in/x", "title": POST, "textualRating": "False"}
FOUND = httpx.Response(200, json={"claims": [{"text": POST, "claimReview": [REVIEW]}]})


class _Api:
    """The real app without models or network; tests change what Google and the link answer."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.google = 200
        self.link = 200

    async def verify(self, **meta: str) -> dict[str, Any]:
        data = {"text": POST, "meta": json.dumps(meta)}
        return (await self.client.post("/v1/verify", data=data)).json()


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
