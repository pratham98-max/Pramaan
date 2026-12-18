"""Optional evidence-grounded multimodal LLM verifier behind USE_MM_LLM flag."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from apps.api.core.config import get_settings
from apps.api.evidence.retrieve import EvidenceCandidate

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
# Gemini often answers 503 "high demand"; trying again usually works.
TOTAL_SECONDS = 30.0


ImageAssessment = Literal["authentic", "ai_generated", "manipulated", "unclear", "none"]


class MMVerifierOutput(BaseModel):
    """Strict structured JSON schema emitted by the optional MM-LLM verifier.

    Contains no URL fields; citations are restricted to retrieved `doc_id` references.
    """

    claim: str = Field(min_length=1, max_length=300)
    supported: Literal["supported", "contradicted", "insufficient"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1, max_length=600)
    cited_doc_ids: list[str] = Field(default_factory=list)
    image_assessment: ImageAssessment = "none"
    image_finding: str | None = Field(default=None, max_length=400)
    image_matches_caption: bool | None = None
    caption_finding: str | None = Field(default=None, max_length=400)


def strip_urls(text: str) -> str:
    """Remove any HTTP(S) or www URLs so the verifier cannot introduce unverified links."""
    return " ".join(_URL_RE.sub("[URL_REMOVED]", text).split())


def sanitize_mm_verifier_output(
    raw_payload: dict[str, Any],
    allowed_doc_ids: set[str],
) -> MMVerifierOutput:
    """Validate strict schema, strip any generated URLs, and enforce retrieved doc_ids only."""
    parsed = MMVerifierOutput.model_validate(raw_payload)
    valid_ids = [doc_id for doc_id in parsed.cited_doc_ids if doc_id in allowed_doc_ids]
    cleaned_finding = strip_urls(parsed.image_finding)[:400] if parsed.image_finding else None
    return MMVerifierOutput(
        claim=strip_urls(parsed.claim),
        supported=parsed.supported,
        confidence=parsed.confidence,
        rationale=strip_urls(parsed.rationale),
        cited_doc_ids=valid_ids,
        image_assessment=parsed.image_assessment,
        image_finding=cleaned_finding,
        image_matches_caption=parsed.image_matches_caption,
        caption_finding=(
            strip_urls(parsed.caption_finding)[:400] if parsed.caption_finding else None
        ),
    )


def build_grounded_prompt(
    post_text: str,
    evidence: list[EvidenceCandidate],
    *,
    has_image: bool = False,
) -> str:
    """Build an evidence-grounded prompt containing only retrieved snippet metadata."""
    image_clause = (
        ' If an image is attached, also set "image_assessment" to one of '
        '"authentic"|"ai_generated"|"manipulated"|"unclear" (inspect only for AI-generation '
        'artifacts and photo manipulation/compositing) and explain in "image_finding" (short '
        'string). Separately, set "image_matches_caption" to false only if the image clearly shows '
        'something different from the post text, else true, and explain in "caption_finding" '
        "(short string)."
        if has_image
        else (
            ' Set "image_assessment": "none" and "image_finding", "image_matches_caption" and '
            '"caption_finding" to null.'
        )
    )
    schema_hint = (
        '{"claim": str, "supported": "supported"|"contradicted"|"insufficient", '
        '"confidence": float, "rationale": str, "cited_doc_ids": [str], '
        '"image_assessment": "authentic"|"ai_generated"|"manipulated"|"unclear"|"none", '
        '"image_finding": str | null, "image_matches_caption": bool | null, '
        '"caption_finding": str | null}.'
    )
    if not evidence:
        return (
            "You are a neutral fact-checking verifier. No external evidence snippets were "
            "retrieved. Analyze the post text and any attached image concisely for factual claims, "
            "reporting style, AI/morphing artifacts, or misinformation cues. Never invent or "
            "output any URLs. Set 'supported' to 'insufficient' (unless clearly fabricated) and "
            f"'cited_doc_ids' to [].{image_clause} Respond strictly as JSON matching keys: "
            f"{schema_hint}\n\nPOST_TEXT:\n{post_text[:2000]}"
        )
    snippets = [
        {
            "doc_id": ev.doc_id,
            "publisher": ev.publisher,
            "date": ev.date,
            "title": ev.title,
            "snippet": ev.snippet,
        }
        for ev in evidence
    ]
    return (
        "You are a neutral fact-checking verifier. Rely ONLY on the retrieved evidence snippets "
        f"below.{image_clause} Never invent or output any URLs. Respond strictly as JSON matching "
        f"keys: {schema_hint}\n\nPOST_TEXT:\n{post_text[:2000]}\n\n"
        f"EVIDENCE_SNIPPETS:\n{json.dumps(snippets, ensure_ascii=False)}"
    )


def detect_classifier_disagreement(classifier_score: int, mm_output: MMVerifierOutput) -> bool:
    """Return True when the MM-LLM verdict directly conflicts with classifier score."""
    if classifier_score >= 60 and mm_output.supported == "contradicted":
        return True
    if classifier_score < 40 and mm_output.supported == "supported":
        return True
    return False


def mm_llm_enabled() -> bool:
    """Whether the verifier is switched on and has a key, so no answer means it failed."""
    return get_settings().use_mm_llm and bool(os.getenv("GEMINI_API_KEY", "").strip())


async def _ask_gemini(
    model: str, key: str, body: dict[str, Any], transport: httpx.AsyncBaseTransport | None
) -> Any:
    """Gemini's JSON reply, trying again when it is busy or slow; None when it never answers."""
    url = f"{_GEMINI_API_BASE}/{model}:generateContent"
    try:
        async with (
            asyncio.timeout(TOTAL_SECONDS),
            httpx.AsyncClient(timeout=TOTAL_SECONDS / 2, transport=transport) as client,
        ):
            while True:
                try:
                    resp = await client.post(url, json=body, headers={"x-goog-api-key": key})
                    if resp.status_code == 200:
                        return resp.json()
                    if resp.status_code < 500 and resp.status_code != 429:
                        return None  # a bad key or request fails the same way again
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(1)
    except TimeoutError:
        return None


async def verify_with_mm_llm(
    post_text: str,
    evidence: list[EvidenceCandidate],
    *,
    image_bytes: bytes | None = None,
    image_mime_type: str = "image/jpeg",
    use_mm_llm: bool | None = None,
    api_key: str | None = None,
    model_name: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MMVerifierOutput | None:
    """Run optional evidence-grounded Gemini verifier when USE_MM_LLM is enabled.

    Returns None when disabled, when no API key is configured, or on upstream failure.
    """
    settings = get_settings()
    enabled = settings.use_mm_llm if use_mm_llm is None else use_mm_llm
    if not enabled:
        return None

    key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None

    model = model_name or str(
        settings.models_config.get("llm", {}).get("model", "gemini-2.5-flash")
    )
    parts: list[dict[str, Any]] = [
        {"text": build_grounded_prompt(post_text, evidence, has_image=bool(image_bytes))}
    ]
    if image_bytes:
        parts.append(
            {
                "inline_data": {
                    "mime_type": image_mime_type,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            }
        )

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }

    try:
        data = await _ask_gemini(model, key, body, transport)
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed_json = json.loads(raw_text)
        if not isinstance(parsed_json, dict):
            return None
    except (KeyError, IndexError, ValueError, TypeError):
        return None

    allowed_ids = {ev.doc_id for ev in evidence}
    try:
        return sanitize_mm_verifier_output(parsed_json, allowed_ids)
    except Exception:
        return None
