"""Language identification and filtering for mr, hi, ta, bn, and en."""

from __future__ import annotations

import unicodedata

from scraper.schema import RawPost

TARGET_LANGS = frozenset({"mr", "hi", "ta", "bn", "en"})
MARATHI_MARKERS = ("आहे", "नाही", "पुणे", "मुंबई", "मराठी", "आणि", "झाले", "येथे", "सांगितले")


def detect_lang(text: str) -> str:
    """Identify text language among mr, hi, ta, bn, en, or 'unk'.

    Args:
        text: Input claim or post text.

    Returns:
        ISO 639-1 code in TARGET_LANGS or 'unk' when insufficient alphabetic content exists.
    """
    normalized = unicodedata.normalize("NFC", text)
    counts = {"devanagari": 0, "tamil": 0, "bengali": 0, "latin": 0}

    for ch in normalized:
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            counts["devanagari"] += 1
        elif 0x0B80 <= code <= 0x0BFF:
            counts["tamil"] += 1
        elif 0x0980 <= code <= 0x09FF:
            counts["bengali"] += 1
        elif ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
            counts["latin"] += 1

    total = sum(counts.values())
    if total < 3:
        return "unk"

    dominant = max(counts, key=lambda key: counts[key])
    if dominant == "tamil":
        return "ta"
    if dominant == "bengali":
        return "bn"
    if dominant == "devanagari":
        if any(marker in normalized for marker in MARATHI_MARKERS):
            return "mr"
        return "hi"
    return "en"


def filter_by_language(
    posts: list[RawPost],
    allowed: frozenset[str] = TARGET_LANGS,
) -> list[RawPost]:
    """Keep posts whose detected or declared language belongs to the allowed set.

    Args:
        posts: List of RawPost items.
        allowed: Set of accepted language codes.

    Returns:
        Filtered list with updated `lang` fields when originally 'unk'.
    """
    kept: list[RawPost] = []
    for post in posts:
        lang = post.lang if post.lang in allowed else detect_lang(post.text)
        if lang in allowed:
            kept.append(post.model_copy(update={"lang": lang}))
    return kept
