"""Build a local index of Google's fact-check file, searched by meaning (ADR-0014).

Google publishes the ratings behind its Fact Check search as one file (about 210 MB). The live
search only finds shared words, so a Hindi post misses a Tamil or English fact-check. Here the
checked claims from allowlisted publishers are embedded with the model the corpus index uses.

Run: python -m retrieval.factcheck_feed              (downloads the file, then embeds it)
     python -m retrieval.factcheck_feed --no-download (uses the saved file)
Writes retrieval/index/feed/ (never committed). Run it again for newer fact-checks.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from apps.api.evidence.link_check import get_allowlisted_domains, is_allowlisted_url
from retrieval.build_corpus import CorpusDoc, _make_doc_id
from retrieval.build_index import VectorIndex
from retrieval.embed import SentenceTransformerEmbedder

URL = "https://storage.googleapis.com/datacommons-feeds/factcheck/latest/data.json"
RAW = Path("data/raw/factcheck_feed/data.json")
OUT = Path("retrieval/index/feed")
EMBEDDER = "models/pretrained/multilingual-e5-base"


def _first(value: Any) -> dict[str, Any]:
    """The file has an object, a list of objects, or nothing in the same place."""
    if isinstance(value, list):
        value = value[0] if value else {}
    return value if isinstance(value, dict) else {}


def slug_words(url: str) -> str:
    """The words in a link. "animation-video-shared-as-moon-landing" says what was checked."""
    parts = [p for p in unquote(urlparse(url).path).split("/") if p]
    return max(parts, key=len).replace("-", " ").replace("_", " ") if parts else ""


def feed_docs(feed: dict[str, Any], domains: set[str]) -> list[CorpusDoc]:
    """One document per rated claim from an allowlisted publisher."""
    docs: dict[tuple[str, str], CorpusDoc] = {}
    for element in feed.get("dataFeedElement", []):
        items = element.get("item") or []
        for item in items if isinstance(items, list) else [items]:
            if not isinstance(item, dict):
                continue
            claim = " ".join(str(item.get("claimReviewed") or "").split())
            url = str(item.get("url") or "")
            rating = str(_first(item.get("reviewRating")).get("alternateName") or "").strip()
            if len(claim) < 8 or not rating or not is_allowlisted_url(url, domains):
                continue
            docs[(claim, url)] = CorpusDoc(
                doc_id=_make_doc_id(url, claim),
                source=str(_first(item.get("author")).get("name") or urlparse(url).hostname)[:120],
                url=url,
                lang="unk",
                title=(slug_words(url) or claim)[:300],
                text=claim[:400],
                published_at=str(item.get("datePublished") or "")[:10] or "unknown",
                label=rating[:200],
            )
    return list(docs.values())


def download(out: Path) -> None:
    """Save the file, replacing the old one only when the whole file has arrived."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    with httpx.stream("GET", URL, timeout=60) as resp:
        resp.raise_for_status()
        with part.open("wb") as fh:
            for chunk in resp.iter_bytes():
                fh.write(chunk)
    part.replace(out)


def main() -> None:
    """Download, filter, embed and save."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-download", action="store_true")
    if not parser.parse_args().no_download:
        download(RAW)
    docs = feed_docs(json.loads(RAW.read_text(encoding="utf-8")), get_allowlisted_domains())
    if not docs:
        raise SystemExit("No rated fact-checks found; kept the old index")
    model = SentenceTransformerEmbedder(EMBEDDER)
    VectorIndex(model.encode([d.text for d in docs]), docs).save(OUT, EMBEDDER)
    print(f"Indexed {len(docs)} fact-checks in {OUT}")


if __name__ == "__main__":
    main()
