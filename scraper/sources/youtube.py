"""Public YouTube Data API v3 adapter (offline dataset building only)."""

from __future__ import annotations

import os
from typing import Any

import httpx

from scraper.pipeline.lang_filter import detect_lang
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost


def parse_youtube_search_response(payload: dict[str, Any]) -> list[RawPost]:
    """Parse YouTube Data API search response items into RawPost records."""
    posts: list[RawPost] = []
    for item in payload.get("items", []):
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        if not video_id or not snippet:
            continue
        title = str(snippet.get("title", "")).strip()
        desc = str(snippet.get("description", "")).strip()
        text = scrub_pii(f"{title}. {desc}".strip(" ."))
        if len(text) < 10:
            continue
        thumb = snippet.get("thumbnails", {}).get("high", {}).get("url")
        posts.append(
            RawPost(
                url=f"https://www.youtube.com/watch?v={video_id}",
                platform="youtube",
                lang=detect_lang(text),
                text=text[:5000],
                image_urls=[thumb] if isinstance(thumb, str) and thumb else [],
                timestamp=snippet.get("publishedAt"),
                author_hash=hash_author_id(str(snippet.get("channelId", "unknown"))),
            )
        )
    return posts


def search_youtube_public(query: str, max_results: int = 20) -> list[RawPost]:
    """Search public YouTube videos when YOUTUBE_API_KEY is configured."""
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("YOUTUBE_API_KEY environment variable is required.")
    params: dict[str, str | int] = {
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": min(max_results, 50),
        "key": api_key,
    }
    with httpx.Client(timeout=10.0) as client:
        resp = client.get("https://www.googleapis.com/youtube/v3/search", params=params)
        resp.raise_for_status()
        return parse_youtube_search_response(resp.json())
