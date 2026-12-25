"""A Tamil or Bengali caption is compared with the image through its English translation."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from apps.api.branches.consistency import ConsistencyBranch
from apps.api.routers import verify


class _Scorer:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def score_pair(self, text: str, image_bytes: bytes) -> dict[str, float]:
        self.seen.append(text)
        return {"cosine_similarity": 0.3, "consistency_score": 0.8}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lang", "english", "status", "seen"),
    [
        ("ta", "A temple opened", "ok", ["A temple opened"]),
        ("ta", "", "unavailable", []),  # Gemini is off
        ("ta", None, "unavailable", []),  # Gemini did not answer
        ("hi", "not needed", "ok", ["post"]),
    ],
)
async def test_caption_language(
    monkeypatch: pytest.MonkeyPatch, lang: Any, english: str | None, status: str, seen: list[str]
) -> None:
    asked = 0

    async def claim_in_english(*_: object, **__: object) -> str:
        nonlocal asked
        asked += 1
        if english is None:
            raise TypeError
        return english

    monkeypatch.setattr(verify, "claim_in_english", claim_in_english)
    scorer = _Scorer()
    branch = ConsistencyBranch(scorer, languages=("en", "hi"))
    request: Any = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(image_slots=asyncio.Semaphore(2)))
    )
    translation = verify._translate_once(request, "post")
    for _ in range(2):  # asked once, even when the fact-check search needs it too
        result = await verify._check_caption(request, branch, "post", lang, b"x", translation)
    assert (result.status, scorer.seen) == (status, seen * 2)
    assert asked == (lang == "ta")
