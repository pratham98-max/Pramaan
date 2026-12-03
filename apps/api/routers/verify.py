"""Verification endpoint (Phase 0 schema-valid stub)."""

from __future__ import annotations

import json
import time
import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from apps.api.core.config import Settings, get_settings
from apps.api.core.lang import SupportedLang, detect_language, normalize_text
from apps.api.schemas.verify import (
    BranchesOutput,
    BranchScore,
    EvidenceItem,
    ExplanationData,
    ImageComparison,
    ReasonItem,
    TokenHighlight,
    VerdictBand,
    VerifyMeta,
    VerifyResponse,
)

router = APIRouter(prefix="/v1", tags=["verify"])


def _score_to_band(score: int, insufficient_evidence: bool) -> VerdictBand:
    if insufficient_evidence:
        return "uncertain"
    if score >= 80:
        return "credible"
    if score >= 60:
        return "likely_credible"
    if score >= 40:
        return "uncertain"
    if score >= 20:
        return "likely_false"
    return "false"


def _build_stub_response(
    *,
    text: str,
    has_image: bool,
    detected_lang: SupportedLang,
    settings: Settings,
    start_ns: int,
) -> VerifyResponse:
    lowered = text.lower()
    model_version = str(settings.models_config.get("version", "0.1.0-stub"))

    if "uncertain" in lowered or len(text.strip()) < 12:
        score = 50
        insufficient = True
        reasons = [
            ReasonItem(
                id="no-evidence",
                icon="source",
                text="Insufficient corroborating sources found in current corpus.",
                detail="Try adding a source link, full post caption, or image for deeper lookup.",
            )
        ]
        evidence: list[EvidenceItem] = []
        highlights: list[TokenHighlight] = []
        stale_flag = False
        image_compare = None
        branches = BranchesOutput(
            text=BranchScore(score=0.50, status="ok", summary="Neutral text signal (stub)"),
            image=BranchScore(
                score=0.50 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="Image check stubbed" if has_image else "No image attached",
            ),
            consistency=BranchScore(
                score=0.50 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="Consistency check stubbed" if has_image else "Requires image",
            ),
            metadata=BranchScore(score=0.50, status="ok", summary="Limited metadata supplied"),
            retrieval=BranchScore(score=0.10, status="ok", summary="No matching evidence found"),
        )
    elif "flood" in lowered or "fake" in lowered or "viral" in lowered or "पुणे" in text:
        score = 24
        insufficient = False
        reasons = [
            ReasonItem(
                id="stale-image",
                icon="clock",
                text="Attached visual matches an older flood report (>30 days earlier).",
                detail="Stubbed reverse-image match indicates reuse of archival imagery.",
            ),
            ReasonItem(
                id="contradicting-factcheck",
                icon="mismatch",
                text="Claim conflicts with published fact-checks from allowlisted sources.",
                detail="Matched against BOOM Live & PIB Fact Check placeholder entries.",
            ),
            ReasonItem(
                id="text-sensational",
                icon="source",
                text="Urgent sharing phrasing increases misinformation risk score.",
                detail="Highlighted tokens reflect Phase 0 stub attribution weights.",
            ),
        ]
        evidence = [
            EvidenceItem(
                title="Fact Check: Old flood visuals shared with misleading Pune claim",
                url="https://www.boomlive.in/fact-check/placeholder-stub-entry",
                publisher="BOOM Live",
                date="2024-07-18",
                stance="contradicts",
                similarity=0.89,
            ),
            EvidenceItem(
                title="PIB Fact Check: Official advisory on viral monsoon alerts",
                url="https://pib.gov.in/PressReleasePage.aspx?PRID=000000",
                publisher="PIB Fact Check",
                date="2024-07-19",
                stance="contradicts",
                similarity=0.81,
            ),
        ]
        first_word = text.split()[0] if text.split() else "viral"
        idx = text.find(first_word)
        highlights = [
            TokenHighlight(
                token=first_word,
                weight=-0.75,
                start=max(0, idx),
                end=max(0, idx) + len(first_word),
            )
        ]
        stale_flag = has_image
        image_compare = (
            ImageComparison(
                earlier_url="https://www.boomlive.in/fact-check/placeholder-stub-image",
                source="BOOM Live Archive",
                first_seen_date="2021-11-12",
            )
            if has_image
            else None
        )
        branches = BranchesOutput(
            text=BranchScore(score=0.28, status="ok", summary="High misinformation phrasing"),
            image=BranchScore(
                score=0.35 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="Archival reuse suspected (stub)" if has_image else "No image attached",
            ),
            consistency=BranchScore(
                score=0.22 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="Low caption-image match (stub)" if has_image else "Requires image",
            ),
            metadata=BranchScore(score=0.30, status="ok", summary="Date mismatch flagged"),
            retrieval=BranchScore(score=0.18, status="ok", summary="Contradicted by 2 sources"),
        )
    else:
        score = 84
        insufficient = False
        reasons = [
            ReasonItem(
                id="source-corroborated",
                icon="match",
                text="Claim aligns with reporting from allowlisted news outlets.",
                detail="Two stubbed credible sources corroborate key entities and dates.",
            ),
            ReasonItem(
                id="consistent-media",
                icon="image" if has_image else "source",
                text=(
                    "Image context matches the stated event and timeframe."
                    if has_image
                    else "Language patterns show neutral, factual reporting."
                ),
            ),
        ]
        evidence = [
            EvidenceItem(
                title="Official release confirms regional infrastructure schedule",
                url="https://www.thehindu.com/news/national/placeholder-stub-entry",
                publisher="The Hindu",
                date="2026-11-28",
                stance="supports",
                similarity=0.87,
            ),
            EvidenceItem(
                title="Factly verification summary on recent civic announcement",
                url="https://factly.in/placeholder-stub-entry",
                publisher="Factly",
                date="2026-11-29",
                stance="related",
                similarity=0.74,
            ),
        ]
        first_word = text.split()[0] if text.split() else "official"
        idx = text.find(first_word)
        highlights = [
            TokenHighlight(
                token=first_word,
                weight=0.65,
                start=max(0, idx),
                end=max(0, idx) + len(first_word),
            )
        ]
        stale_flag = False
        image_compare = None
        branches = BranchesOutput(
            text=BranchScore(score=0.86, status="ok", summary="Credible factual tone (stub)"),
            image=BranchScore(
                score=0.88 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="No manipulation detected (stub)" if has_image else "No image attached",
            ),
            consistency=BranchScore(
                score=0.85 if has_image else 0.0,
                status="ok" if has_image else "skipped",
                summary="Caption aligns with visual (stub)" if has_image else "Requires image",
            ),
            metadata=BranchScore(score=0.82, status="ok", summary="Consistent post metadata"),
            retrieval=BranchScore(score=0.84, status="ok", summary="Supported by allowlisted news"),
        )

    elapsed_ms = max(1, int((time.perf_counter_ns() - start_ns) / 1_000_000))
    return VerifyResponse(
        verification_id=f"stub-{uuid.uuid4().hex[:12]}",
        detected_lang=detected_lang,
        score=score,
        band=_score_to_band(score, insufficient),
        insufficient_evidence=insufficient,
        branches=branches,
        reasons=reasons,
        evidence=evidence,
        explanations=ExplanationData(
            token_highlights=highlights,
            gradcam_alt=(
                "Placeholder Grad-CAM focus map (available in Phase 6)." if has_image else None
            ),
            stale_image_flag=stale_flag,
            image_compare=image_compare,
        ),
        model_versions={
            "pipeline": model_version,
            "text": str(settings.models_config.get("text", {}).get("primary", "xlm-roberta-base")),
            "image": str(settings.models_config.get("image", {}).get("forensics", "vit-base")),
        },
        latency_ms=elapsed_ms,
        is_stub=True,
    )


@router.post("/verify", response_model=VerifyResponse)
async def verify_post(
    text: Annotated[str, Form()],
    image: Annotated[UploadFile | None, File()] = None,
    meta: Annotated[str | None, Form()] = None,
) -> VerifyResponse:
    """Verify a social-media post (Phase 0 schema-valid stub)."""
    start_ns = time.perf_counter_ns()
    settings = get_settings()

    normalized_text = normalize_text(text)
    if not normalized_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Post text must not be empty.",
        )
    if len(normalized_text) > settings.max_text_chars:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Text exceeds maximum length of {settings.max_text_chars} characters.",
        )

    if meta:
        try:
            VerifyMeta.model_validate(json.loads(meta))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid meta JSON payload.",
            ) from exc

    has_image = False
    if image is not None:
        content_type = (image.content_type or "").lower()
        if content_type not in settings.allowed_image_mime_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported image format. Allowed: jpeg, png, webp.",
            )
        raw_bytes = await image.read()
        if len(raw_bytes) > settings.max_image_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Image exceeds maximum allowed size of 5 MB.",
            )
        has_image = len(raw_bytes) > 0

    detected_lang = detect_language(normalized_text)
    return _build_stub_response(
        text=normalized_text,
        has_image=has_image,
        detected_lang=detected_lang,
        settings=settings,
        start_ns=start_ns,
    )
