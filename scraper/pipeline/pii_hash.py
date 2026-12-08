"""PII scrubbing and author identifier hashing for offline dataset building."""

from __future__ import annotations

import hashlib
import os
import re

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s\-()]{7,15}\d)(?!\w)")
HANDLE_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{2,30}\b")


def hash_author_id(author_id: str, salt: str | None = None) -> str:
    """Return a salted SHA-256 hex digest for an author handle or ID.

    Args:
        author_id: Raw author identifier or handle.
        salt: Secret salt; falls back to HASH_SALT env var or a deterministic dev salt.

    Returns:
        64-character hex digest string.
    """
    resolved_salt = salt if salt is not None else os.getenv("HASH_SALT", "pramaan-scraper-salt")
    normalized = author_id.strip().lower() or "anonymous"
    return hashlib.sha256(f"{resolved_salt}:{normalized}".encode()).hexdigest()


def scrub_pii(text: str, mask_mentions: bool = False) -> str:
    """Remove email addresses and phone numbers (and optionally @mentions) from text.

    Args:
        text: Input caption or claim text.
        mask_mentions: When True, replace @handle mentions with '[USER]'.

    Returns:
        Scrubbed text with collapsed whitespace.
    """
    cleaned = EMAIL_RE.sub("[EMAIL]", text)
    cleaned = PHONE_RE.sub("[PHONE]", cleaned)
    if mask_mentions:
        cleaned = HANDLE_RE.sub("[USER]", cleaned)
    return " ".join(cleaned.split())
