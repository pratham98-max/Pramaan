"""Google's fact-check file, searched by meaning, and when one of its ratings counts."""

from __future__ import annotations

from typing import Any

import pytest

from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.routers.verify import _rating_counts
from apps.api.schemas.verify import EvidenceItem
from retrieval import factcheck_feed


def _item(stance: Any) -> EvidenceItem:
    return EvidenceItem(
        publisher="BOOM",
        title="t",
        url="https://www.boomlive.in/a",
        date="2024-01-01",
        similarity=0.9,
        stance=stance,
    )


def _found(**how: bool) -> EvidenceCandidate:
    return EvidenceCandidate(
        doc_id="d",
        publisher="BOOM",
        source_type="factcheck_api",
        title="t",
        url="https://www.boomlive.in/a",
        date="2024-01-01",
        snippet="s",
        similarity=0.9,
        **how,
    )


@pytest.mark.parametrize(
    ("stance", "answer", "by_words", "by_meaning"),
    [
        ("contradicts", "refutes", True, True),
        ("contradicts", "neither", False, False),
        ("contradicts", "confirms", False, False),  # a rumour that has come true
        ("supports", "confirms", True, True),
        ("supports", "neither", False, False),
        ("contradicts", None, True, False),  # the AI is off: only the post's own words count
        ("related", None, True, True),
    ],
)
def test_when_a_rating_counts(
    stance: str, answer: str | None, by_words: bool, by_meaning: bool
) -> None:
    proves = {"d": answer} if answer else {}
    assert _rating_counts(_item(stance), _found(), proves) is by_words
    assert _rating_counts(_item(stance), _found(by_meaning=True), proves) is by_meaning


def test_link_words_become_the_title() -> None:
    words = factcheck_feed.slug_words("https://www.boomlive.in/fact-check/old-video-of-flood-123")
    assert words == "old video of flood 123"


def test_only_rated_claims_from_listed_publishers_are_kept() -> None:
    good = {
        "claimReviewed": "Lemon water  cures dengue",
        "url": "https://www.boomlive.in/lemon-water-dengue",
        "reviewRating": {"alternateName": "False"},
        "author": [{"name": "BOOM"}],
        "datePublished": "2024-01-01T10:00:00",
    }
    items = [
        good,
        dict(good),  # the same one twice
        good | {"url": "https://boomlive.in.evil.example/lemon"},
        good | {"reviewRating": None},
        good | {"claimReviewed": ""},
    ]
    feed = {"dataFeedElement": [{"item": items}, {"item": None}, {}]}
    docs = factcheck_feed.feed_docs(feed, {"boomlive.in"})
    assert [(d.source, d.title, d.text, d.label, d.published_at) for d in docs] == [
        ("BOOM", "lemon water dengue", "Lemon water cures dengue", "False", "2024-01-01")
    ]
