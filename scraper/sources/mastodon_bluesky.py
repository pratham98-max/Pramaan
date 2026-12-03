"""Public Mastodon / Bluesky timeline adapter (offline dataset building only)."""

from __future__ import annotations

import re
from typing import Any

import httpx

from scraper.pipeline.lang_filter import detect_lang
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost
from scraper.sources.factcheck_sites import USER_AGENT

_TAG_RE = re.compile(r"<[^>]+>")


def parse_mastodon_statuses(statuses: list[dict[str, Any]]) -> list[RawPost]:
    """Parse public Mastodon status JSON objects into RawPost records."""
    posts: list[RawPost] = []
    for status in statuses:
        if status.get("visibility") not in (None, "public"):
            continue
        raw_html = str(status.get("content", ""))
        plain = scrub_pii(_TAG_RE.sub(" ", raw_html), mask_mentions=True)
        if len(plain) < 10:
            continue
        media = [
            str(att["url"])
            for att in status.get("media_attachments", [])
            if att.get("type") == "image" and att.get("url")
        ]
        acct = str(status.get("account", {}).get("acct", "anonymous"))
        posts.append(
            RawPost(
                url=str(status.get("url", "")),
                platform="mastodon",
                lang=status.get("language") or detect_lang(plain),
                text=plain[:5000],
                image_urls=media,
                timestamp=status.get("created_at"),
                author_hash=hash_author_id(acct),
            )
        )
    return posts


def fetch_mastodon_public_timeline(
    instance: str = "mastodon.social",
    limit: int = 20,
) -> list[RawPost]:
    """Fetch public local/federated Mastodon timeline posts."""
    url = f"https://{instance}/api/v1/timelines/public?limit={min(limit, 40)}"
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=10.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return parse_mastodon_statuses(resp.json())
