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
    "true",
    "authentic",
    "अधिकृत",
    "जाहीर",
    "आधिकारिक",
    "सही",
)
_WORD_RE = re.compile(r"\w+", re.UNICODE)


class StanceClassifier(Protocol):
    """Protocol for claim-evidence stance classification."""

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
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
    ) -> EvidenceStance:
        """Classify stance without downloading large NLI weights."""
        claim_tokens = {t.lower() for t in _WORD_RE.findall(claim) if len(t) > 2}
        ev_tokens = {t.lower() for t in _WORD_RE.findall(evidence_text) if len(t) > 2}
        overlap = (len(claim_tokens & ev_tokens) / max(1, len(claim_tokens))) if claim_tokens else 0

        if overlap < 0.12:
            return "unrelated"

        combined_hint = f"{verdict_hint or ''} {evidence_text}".lower()
        if verdict_hint and any(m in verdict_hint.lower() for m in _REFUTE_MARKERS):
            return "contradicts"
        if any(m in combined_hint for m in _REFUTE_MARKERS):
            return "contradicts"
        if any(m in combined_hint for m in _SUPPORT_MARKERS) and overlap >= 0.25:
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
    ) -> EvidenceStance:
        """Classify claim vs evidence using multilingual XNLI entailment."""
        del verdict_hint
        labels = ["supports the claim", "contradicts the claim", "unrelated to the claim"]
        out = self._pipe(evidence_text, candidate_labels=labels, hypothesis_template="{}: " + claim)
        top_label = str(out["labels"][0])
        if "supports" in top_label:
            return "supports"
        if "contradicts" in top_label:
            return "contradicts"
        return "unrelated"
