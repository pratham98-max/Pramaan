"""The demo start command must notice a bad answer, not only pass a good one."""

from __future__ import annotations

import re
import socket
from typing import Any

from scripts.start_demo import FALSE, POSTS, ROOT, DemoPost, port_user, problems


def _body(band: str, reasons: list[str], search: str = "ok", image: str = "trufor") -> Any:
    return {
        "band": band,
        "reasons": [{"id": reason} for reason in reasons],
        "branches": {"retrieval": {"status": search}},
        "model_versions": {"image": image},
    }


def test_each_problem_is_named() -> None:
    post = DemoPost("x", FALSE, image="photo.png", reason="stale_image", not_reason="ai_image")
    assert problems(post, _body("false", ["stale_image", "mm_llm_verified"])) == []
    bad = " ".join(problems(post, _body("uncertain", ["ai_image"], "unavailable", "ela-exif")))
    for part in ("expected", '"stale_image" is missing', '"ai_image" should not', "search failed"):
        assert part in bad
    assert "AI did not answer" in bad and "edited-photo model is missing" in bad


def test_a_picture_whose_words_were_not_read_is_a_problem() -> None:
    post = DemoPost("", FALSE, image="data/samples/demo_poster_hi.png")
    body = _body("false", ["mm_llm_verified"])
    assert problems(post, body | {"image_text": "गरम नींबू पानी"}) == []
    unread = _body("uncertain", ["image_text_not_read"], "skipped") | {"image_text": None}
    bad = " ".join(problems(post, unread))
    assert "not read" in bad and "GOOGLE_FACTCHECK_API_KEY" not in bad
    assert post.name == "demo_poster_hi.png"


def test_a_used_port_is_noticed() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert port_user(port)
    assert port_user(port) is None


def test_the_examples_in_the_popup_are_checked_before_a_demonstration() -> None:
    source = (ROOT / "apps/extension/src/lib/examples.ts").read_text(encoding="utf-8")
    examples = re.findall(r'text: "(.+)"', source)
    assert len(examples) == source.count("id:") > 0
    assert set(examples) <= {post.text for post in POSTS if not post.image}
