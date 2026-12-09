"""NLI-based and lexical fallback stance classification (supports/contradicts/related)."""

from __future__ import annotations

import re
from typing import Any, Protocol

from apps.api.schemas.verify import EvidenceStance

_REFUTE_MARKERS = (
    "false",
    "fake",
    "misleading",
    "hoax",
    "debunk",
    "fabricated",
    "old photo",
    "altered",
    "not true",
    "खोटे",
    "बनावट",
    "दिशाभूल",
    "झूठ",
    "फर्जी",
    "भ्रामक",
    "போலி",
    "தவறான",
    "ভুয়া",
    "মিথ্যা",
)
_SUPPORT_MARKERS = (
    "confirmed",
    "official",
    "announced",
    "verified",
    "credible",
    "corroborated",
    "true",
    "authentic",
    "अधिकृत",
    "जाहीर",
    "आधिकारिक",
    "सही",
)
_WORD_RE = re.compile(r"\w+", re.UNICODE)
_STANCE_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "not",
        "but",
        "you",
        "your",
        "today",
        "news",
        "video",
        "photo",
        "image",
        "report",
        "reported",
        "says",
        "said",
        "share",
        "shared",
        "claim",
        "claims",
        "viral",
        "india",
        "after",
        "before",
        "near",
        "over",
        "into",
        "about",
        "here",
        "what",
        "when",
        "where",
        "who",
        "how",
        "new",
        "media",
        "social",
        "man",
        "woman",
        "men",
        "women",
        "people",
        "person",
        "case",
        "police",
        "state",
        "city",
        "country",
        "world",
        "public",
        "online",
        "internet",
        "post",
        "false",
        "fake",
        "falsely",
        "scripted",
        "altered",
        "out",
        "context",
        "old",
        "young",
        "first",
        "year",
        "years",
        "time",
        "day",
        "days",
        "month",
        "week",
        "make",
        "made",
        "shows",
        "show",
        "seen",
        "one",
        "two",
        "many",
        "being",
        "girl",
        "boy",
        "father",
        "mother",
    }
)


def _content_tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in _WORD_RE.findall(text)
        if len(t) > 2 and t.lower() not in _STANCE_STOPWORDS
    }


class StanceClassifier(Protocol):
    """Protocol for claim-evidence stance classification."""

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Predict stance of `evidence_text` toward `claim`."""
        ...


class LexicalStanceClassifier:
    """Lightweight deterministic stance classifier using verdict hints and token overlap."""

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Classify stance without downloading large NLI weights."""
        claim_tokens = _content_tokens(claim)
        ev_tokens = _content_tokens(evidence_text)
        shared = claim_tokens & ev_tokens
        overlap = (len(shared) / max(1, len(claim_tokens))) if claim_tokens else 0.0
        jaccard = (len(shared) / max(1, len(claim_tokens | ev_tokens))) if shared else 0.0

        min_jaccard = 0.04 if (source_type == "factcheck_api" or len(claim_tokens) <= 3) else 0.08
        if overlap < 0.28 or jaccard < min_jaccard:
            return "unrelated"
        if len(claim_tokens) >= 4 and len(shared) < 2:
            return "unrelated"

        combined_hint = f"{verdict_hint or ''} {evidence_text}".lower()
        if verdict_hint and any(m in verdict_hint.lower() for m in _REFUTE_MARKERS):
            return "contradicts"
        if any(m in combined_hint for m in _REFUTE_MARKERS):
            return "contradicts"
        if any(m in combined_hint for m in _SUPPORT_MARKERS) and overlap >= 0.25:
            return "supports"
        if (
            source_type in {"news_api", "rss"}
            and (not verdict_hint or verdict_hint.lower() in {"credible", "verified"})
            and overlap >= 0.25
        ):
            return "supports"
        return "related"


class NLIStanceClassifier:
    """Zero-shot NLI stance classifier wrapping joeddav/xlm-roberta-large-xnli."""

    def __init__(self, model_name: str = "joeddav/xlm-roberta-large-xnli") -> None:
        from transformers import pipeline

        self._pipe: Any = pipeline("zero-shot-classification", model=model_name)

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Classify claim vs evidence using multilingual XNLI entailment."""
        del verdict_hint, source_type
        labels = ["supports the claim", "contradicts the claim", "unrelated to the claim"]
        out = self._pipe(evidence_text, candidate_labels=labels, hypothesis_template="{}: " + claim)
        top_label = str(out["labels"][0])
        if "supports" in top_label:
            return "supports"
        if "contradicts" in top_label:
            return "contradicts"
        return "unrelated"
