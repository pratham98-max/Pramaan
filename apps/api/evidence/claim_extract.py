"""LLM-free multilingual claim extraction via sentence ranking."""

from __future__ import annotations

import re

_SENTENCE_SPLIT_RE = re.compile(r"[.!?।\n]+")
_DIGIT_RE = re.compile(r"\d")
_CLAIM_CUES = (
    "announced",
    "confirmed",
    "closed",
    "banned",
    "free",
    "viral",
    "flood",
    "died",
    "दावा",
    "जाहीर",
    "बंद",
    "व्हायरल",
    "खोटे",
    "अफवा",
    "மூட",
    "போலி",
    "বন্ধ",
    "ভুয়া",
)


def _score_sentence(sentence: str) -> float:
    tokens = sentence.split()
    if len(tokens) < 3:
        return 0.0
    score = min(len(tokens), 25) / 25.0
    if _DIGIT_RE.search(sentence):
        score += 0.45
    lowered = sentence.lower()
    if any(cue in lowered for cue in _CLAIM_CUES):
        score += 0.5
    if any(tok[:1].isupper() for tok in tokens[1:]):
        score += 0.2
    return score


def extract_claims(text: str, max_claims: int = 3) -> list[str]:
    """Extract top check-worthy claim sentences from a post without an LLM.

    Args:
        text: Normalized post caption or text.
        max_claims: Maximum number of ranked sentences to return.

    Returns:
        Ordered list of claim strings (falls back to full trimmed text if short).
    """
    cleaned = " ".join(text.split())
    if not cleaned:
        return []

    raw_parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(cleaned) if part.strip()]
    if not raw_parts:
        return [cleaned]

    ranked = sorted(raw_parts, key=_score_sentence, reverse=True)
    selected = [s for s in ranked[:max_claims] if len(s.split()) >= 3]
    return selected if selected else [cleaned]
