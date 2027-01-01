"""One exact sentence from Wikipedia about a claim that no fact-checker rated (ADR-0021)."""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from apps.api.evidence.link_check import USER_AGENT
from apps.api.evidence.stance import content_tokens

_API = "https://en.wikipedia.org/w/api.php"
_ARTICLES = 5
_SENTENCES = 12
_SMALL_WORDS = frozenset({"a", "an", "and", "at", "in", "men", "of", "on", "s", "the"})
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“])|\n+")

# Gets the claim and the sentences; answers with the place of one of them and its translation.
Pick = Callable[[str, list[str]], Awaitable[tuple[int, str] | None]]


class WikipediaUnavailableError(RuntimeError):
    """Wikipedia did not answer, so finding nothing does not mean there is nothing."""


@dataclass(frozen=True)
class WikipediaSentence:
    """A sentence copied from one version of an article."""

    title: str
    url: str
    date: str
    sentence: str
    translation: str


async def _search(claim: str, transport: httpx.AsyncBaseTransport | None) -> list[dict[str, Any]]:
    """The first section of the articles found, best first.

    The first section only: it is what most people read and correct. Deep inside other articles
    were a wrong year of death and a film's conspiracy theory, and both backed false posts.
    """
    params: dict[str, str | int] = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "generator": "search",
        "gsrsearch": claim[:200],
        "gsrlimit": _ARTICLES,
        "prop": "extracts|revisions|pageprops",
        "ppprop": "disambiguation",
        "exintro": 1,
        "explaintext": 1,
        "exlimit": "max",
        "rvprop": "ids|timestamp",
    }
    async with httpx.AsyncClient(
        timeout=5.0, transport=transport, headers={"User-Agent": USER_AGENT}
    ) as client:
        for wait in (1.0, 0.0):  # asked twice: the search is sometimes "too busy"
            try:
                resp = await client.get(_API, params=params)
                body = resp.json() if resp.status_code == 200 else None
            except (httpx.HTTPError, ValueError):
                body = None
            if isinstance(body, dict) and "error" not in body:
                pages = (body.get("query") or {}).get("pages", [])
                return sorted(pages, key=lambda page: int(page["index"]))
            await asyncio.sleep(wait)
    raise WikipediaUnavailableError


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold())) - _SMALL_WORDS


def _closest(claim: str, pages: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str]]:
    """The sentences that share most with the claim; a word many sentences have counts little."""
    wanted = content_tokens(claim)
    pool = [
        (page, sentence, content_tokens(sentence) & wanted)
        for page in pages
        # Only an article about something the claim names: "The Taj Story" is a film.
        if _words(page["title"]) <= _words(claim) and "pageprops" not in page  # a list of meanings
        for part in _SENTENCE_END.split(str(page.get("extract") or ""))
        if 30 <= len(sentence := " ".join(part.split())) <= 400
    ]
    seen = Counter(word for _, _, shared in pool for word in shared)
    pool.sort(key=lambda entry: -sum(seen[word] ** -0.5 for word in entry[2]))
    return [(page, sentence) for page, sentence, shared in pool[:_SENTENCES] if shared]


async def look_up(
    claim: str, pick: Pick, *, transport: httpx.AsyncBaseTransport | None = None
) -> WikipediaSentence | None:
    """The sentence `pick` chooses for the English `claim`, or None.

    `pick` answers with a number, so a sentence that is not in the article cannot be shown.
    Raises WikipediaUnavailableError when Wikipedia does not answer.
    """
    sentences = _closest(claim, await _search(claim, transport))
    picked = await pick(claim, [sentence for _, sentence in sentences]) if sentences else None
    if picked is None:
        return None
    place, translation = picked
    page, sentence = sentences[place]
    revision = page["revisions"][0]
    # The version that was read: the article may change tomorrow.
    link = urlencode({"title": page["title"], "oldid": revision["revid"]})
    return WikipediaSentence(
        title=str(page["title"]),
        url=f"https://en.wikipedia.org/w/index.php?{link}",
        date=str(revision["timestamp"])[:10],
        sentence=sentence,
        translation=translation,
    )
