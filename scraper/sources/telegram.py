"""Public Telegram channel adapter (public web preview / Telethon public-only)."""

from __future__ import annotations

from scraper.pipeline.lang_filter import detect_lang
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost


def normalize_public_telegram_message(
    *,
    channel: str,
    message_id: int,
    text: str,
    timestamp: str | None = None,
    image_urls: list[str] | None = None,
) -> RawPost | None:
    """Normalize a single public Telegram channel message into a RawPost.

    Private groups or non-public channels must never be passed to this helper.
    """
    cleaned = scrub_pii(text, mask_mentions=True)
    if len(cleaned) < 10:
        return None
    slug = channel.lstrip("@").strip()
    return RawPost(
        url=f"https://t.me/{slug}/{message_id}",
        platform="telegram",
        lang=detect_lang(cleaned),
        text=cleaned[:5000],
        image_urls=image_urls or [],
        timestamp=timestamp,
        author_hash=hash_author_id(slug),
    )
