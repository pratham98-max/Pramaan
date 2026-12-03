"""Unicode normalization and lightweight script-based language detection."""

from __future__ import annotations

import unicodedata
from typing import Literal

SupportedLang = Literal["en", "mr", "hi", "ta", "bn"]


def normalize_text(text: str) -> str:
    """Normalize input text to Unicode NFC and trim outer whitespace."""
    return unicodedata.normalize("NFC", text).strip()


def detect_language(text: str) -> SupportedLang:
    """Detect script-level language among en, mr, hi, ta, bn for Phase 0 stub."""
    devanagari_count = 0
    tamil_count = 0
    bengali_count = 0

    for ch in text:
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            devanagari_count += 1
        elif 0x0B80 <= code <= 0x0BFF:
            tamil_count += 1
        elif 0x0980 <= code <= 0x09FF:
            bengali_count += 1

    if tamil_count > 0:
        return "ta"
    if bengali_count > 0:
        return "bn"
    if devanagari_count > 0:
        marathi_markers = ("आहे", "नाही", "पुणे", "मुंबई", "मराठी", "आणि", "झाले")
        if any(marker in text for marker in marathi_markers):
            return "mr"
        return "hi"
    return "en"
