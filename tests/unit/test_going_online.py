"""What must hold before the API is reachable by strangers (known-defects D9 to D13)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from io import BytesIO
from typing import Any

import httpx
import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session

from apps.api.core import security
from apps.api.core.config import Settings, get_settings
from apps.api.core.rate_limit import SlidingWindowRateLimiter, _client_key
from apps.api.db.models import FeedbackRecord, VerificationRecord
from apps.api.db.session import init_db
from apps.api.main import create_app
from apps.api.routers.verify import _fetch_image_from_url, _image_dhash


@pytest_asyncio.fixture
async def api(tmp_path: Any) -> AsyncIterator[tuple[Any, httpx.AsyncClient]]:
    app = create_app()
    async with app.router.lifespan_context(app):
        engine, app.state.db_session_factory = init_db(f"sqlite:///{tmp_path}/t.db")
        with app.state.db_session_factory() as s:
            s.add(
                VerificationRecord(
                    id="real", post_hash="h", lang="en", score=50, band="b", model_versions_json=""
                )
            )
            s.commit()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as client:
            yield app, client
        engine.dispose()


FEEDBACK = {"verification_id": "real", "user_label": "misleading"}
ADMIN = {"Authorization": "Bearer test-admin-token"}


@pytest.mark.asyncio
async def test_a_faked_address_does_not_reset_the_limit_and_feedback_is_limited(api: Any) -> None:
    app, client = api
    app.state.rate_limiter = SlidingWindowRateLimiter(max_requests=2)
    codes = [
        (
            await client.post(
                "/v1/feedback", json=FEEDBACK, headers={"X-Forwarded-For": f"9.9.9.{i}"}
            )
        ).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 429]


def test_one_ipv6_user_is_one_client_and_old_clients_are_forgotten() -> None:
    assert _client_key("2001:db8:1:2::1") == _client_key("2001:db8:1:2:ffff::9")
    assert _client_key("203.0.113.7") == "203.0.113.7"
    limiter = SlidingWindowRateLimiter(window_seconds=1)
    for i in range(10_001):
        limiter._hits[str(i)].append(-100.0)
    assert limiter.check("new") and len(limiter._hits) == 1


@pytest.mark.asyncio
async def test_feedback_needs_a_real_result_and_is_reviewed_once(api: Any) -> None:
    app, client = api
    made_up = await client.post("/v1/feedback", json={**FEEDBACK, "verification_id": "x"})
    assert made_up.status_code == 404
    fb = (await client.post("/v1/feedback", json=FEEDBACK)).json()["feedback_id"]
    url = f"/v1/admin/feedback/{fb}/review"
    first = await client.post(url, headers=ADMIN, json={"status": "approved"})
    again = await client.post(url, headers=ADMIN, json={"status": "rejected"})
    assert (first.status_code, again.status_code) == (200, 409)
    with app.state.db_session_factory() as s:
        assert s.get(FeedbackRecord, fb).status == "approved"


@pytest.mark.asyncio
async def test_feedback_works_on_a_result_that_was_shown_but_not_saved(api: Any) -> None:  # D20
    app, client = api
    app.state.explain_cache.set("unsaved", object())  # every result shown is in this cache
    resp = await client.post("/v1/feedback", json={**FEEDBACK, "verification_id": "unsaved"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_two_admins_cannot_both_review_one_item(api: Any) -> None:  # D21
    app, client = api
    fb = (await client.post("/v1/feedback", json=FEEDBACK)).json()["feedback_id"]
    factory = app.state.db_session_factory
    other_admin_done: list[bool] = []
    ours_wrote: list[bool] = []

    def reviewer_session() -> Session:
        session = factory()

        @event.listens_for(session, "do_orm_execute")
        def other_admin_in_between(state: ORMExecuteState) -> Any:
            if not state.is_select:
                ours_wrote.append(True)
            if ours_wrote or other_admin_done:
                return None  # run the statement as usual
            result = state.invoke_statement().freeze()  # read to the end, so SQLite lets go
            with factory() as other:  # ours has read the row and not written: the other admin
                other.get(FeedbackRecord, fb).status = "rejected"
                other.commit()
            other_admin_done.append(True)
            return result()

        return session

    app.state.db_session_factory = reviewer_session
    resp = await client.post(
        f"/v1/admin/feedback/{fb}/review", headers=ADMIN, json={"status": "approved"}
    )
    with factory() as s:
        stored = s.get(FeedbackRecord, fb).status
    if other_admin_done:  # the other admin got there first, so ours must not count
        assert (resp.status_code, stored) == (409, "rejected")
    else:  # ours changed the row in one step, before anyone could read it
        assert (resp.status_code, stored) == (200, "approved")


@pytest.mark.asyncio
async def test_the_example_admin_token_opens_nothing(
    api: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, client = api
    letters = await client.get(
        "/v1/admin/feedback", headers={"Authorization": "Bearer é".encode("latin-1")}
    )
    assert letters.status_code == 403
    for token in ("change_me_local_admin_token", ""):
        monkeypatch.setattr(get_settings(), "admin_bearer_token", token)
        resp = await client.get("/v1/admin/feedback", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403


def test_production_needs_its_own_secrets() -> None:
    with pytest.raises(RuntimeError, match="HASH_SALT"):
        Settings(
            app_env="production", admin_bearer_token="own" * 9, hash_salt="change_me_x"
        ).check_production()
    Settings(app_env="production", admin_bearer_token="own" * 9, hash_salt="s").check_production()


@pytest.mark.asyncio
async def test_a_huge_or_unsized_request_is_refused_before_it_is_read(api: Any) -> None:
    _, client = api
    big = await client.post("/v1/verify", content=b"x" * (6 * 1024 * 1024 + 1))

    async def chunks() -> AsyncIterator[bytes]:
        yield b"x"

    unsized = await client.post("/v1/verify", content=chunks())
    assert (big.status_code, unsized.status_code) == (413, 411)


def _picture(fmt: str, size: tuple[int, int] = (64, 64)) -> bytes:
    out = BytesIO()
    Image.effect_noise(size, 50).convert("L").save(out, fmt)
    return out.getvalue()


def test_only_jpeg_png_and_webp_are_opened_whatever_the_label_says() -> None:
    assert all(_image_dhash(_picture(f)) for f in ("JPEG", "PNG", "WEBP"))
    assert not any(_image_dhash(_picture(f)) for f in ("GIF", "BMP", "TIFF"))
    out = BytesIO()
    Image.new("1", (6000, 6000)).save(out, "PNG")
    assert _image_dhash(out.getvalue()) is None


@pytest.mark.asyncio
async def test_an_image_is_fetched_from_the_address_that_was_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = iter(["93.184.216.34", "127.0.0.1"])  # the name moves to this computer afterwards
    monkeypatch.setattr(
        security.socket, "getaddrinfo", lambda *_: [(0, 0, 0, "", (next(answers), 0))]
    )
    seen: list[httpx.Request] = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(302, headers={"location": "/next.png"})

    got = await _fetch_image_from_url(
        "https://img.example/a.png", get_settings(), transport=httpx.MockTransport(server)
    )
    assert got is None and len(seen) == 1  # the second look-up said 127.0.0.1
    assert seen[0].url.host == "93.184.216.34" and seen[0].headers["host"] == "img.example"
    assert seen[0].extensions["sni_hostname"] == "img.example"


@pytest.mark.asyncio
async def test_a_download_stops_at_the_size_limit() -> None:
    sent = 0

    async def endless() -> AsyncIterator[bytes]:
        nonlocal sent
        while True:
            sent += 1
            yield b"x" * 1024 * 1024

    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=endless()))
    got = await _fetch_image_from_url(
        "http://x/a.png", get_settings(), transport=transport, require_public_dns=False
    )
    assert got is None and sent <= 7
