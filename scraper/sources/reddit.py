"""Public Reddit JSON/API adapter (offline dataset building only)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from scraper.pipeline.lang_filter import detect_lang
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost
from scraper.sources.factcheck_sites import USER_AGENT


def parse_reddit_listing(payload: dict[str, Any]) -> list[RawPost]:
    """Convert a public Reddit `.json` listing payload into PII-scrubbed RawPost items."""
    children = payload.get("data", {}).get("children", [])
    posts: list[RawPost] = []
    for child in children:
        data = child.get("data", {})
        if data.get("over_18"):
            continue
        title = str(data.get("title", "")).strip()
        selftext = str(data.get("selftext", "")).strip()
        text = scrub_pii(f"{title}. {selftext}".strip(" ."), mask_mentions=True)
        if len(text) < 10:
            continue
        permalink = str(data.get("permalink", ""))
        url = f"https://www.reddit.com{permalink}" if permalink else str(data.get("url", ""))
        created_utc = data.get("created_utc")
        ts = (
            datetime.fromtimestamp(float(created_utc), tz=UTC).isoformat()
            if created_utc is not None
            else None
        )
        img_url = str(data.get("url_overridden_by_dest", ""))
        image_urls = [img_url] if img_url.endswith((".jpg", ".jpeg", ".png", ".webp")) else []
        posts.append(
            RawPost(
                url=url,
                platform="reddit",
                lang=detect_lang(text),
                text=text[:5000],
                image_urls=image_urls,
                timestamp=ts,
                author_hash=hash_author_id(str(data.get("author", "anonymous"))),
            )
        )
    return posts


def fetch_subreddit_public(subreddit: str, limit: int = 25) -> list[RawPost]:
    """Fetch recent public posts from a subreddit using public JSON endpoint."""
    url = f"https://www.reddit.com/r/{subreddit}/new.json?limit={min(limit, 100)}"
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=10.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return parse_reddit_listing(resp.json())
