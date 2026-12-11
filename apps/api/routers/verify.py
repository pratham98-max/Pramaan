"""Verification router wiring parallel branches, evidence, fusion, and explainability."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from io import BytesIO
from typing import Annotated, Any
from urllib.parse import urljoin

import httpx
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from PIL import Image

from apps.api.branches.base import BranchResult
from apps.api.core.config import Settings, get_settings
from apps.api.core.lang import SupportedLang, detect_language, normalize_text
from apps.api.core.logging import log_verification_event
from apps.api.core.rate_limit import enforce_rate_limit
from apps.api.core.security import hash_text, is_safe_public_url
from apps.api.db.models import VerificationRecord
from apps.api.evidence.claim_extract import extract_claims
from apps.api.evidence.link_check import validate_evidence_url
from apps.api.evidence.live_lookup import (
    dedupe_candidates,
    lookup_allowlisted_news,
    lookup_allowlisted_rss,
    lookup_google_factcheck,
)
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.reverse_image import (
    ReverseImageMatch,
    evaluate_stale_image,
)
from apps.api.explain.gradcam import generate_gradcam_overlay
from apps.api.explain.reasons import build_reasons
from apps.api.explain.text_shap import explain_text_shap
from apps.api.fusion.early import combine_branch_results
from apps.api.llm.mm_verifier import verify_with_mm_llm
from apps.api.schemas.verify import (
    BranchesOutput,
    BranchScore,
    EvidenceItem,
    ExplanationData,
    ImageComparison,
    TokenHighlight,
    VerifyMeta,
    VerifyResponse,
)
from ml.image.ela import compute_dhash

router = APIRouter(prefix="/v1", tags=["verify"])


def _to_branch_score(res: BranchResult) -> BranchScore:
    status_val = res.status if res.status in {"ok", "skipped", "unavailable"} else "unavailable"
    return BranchScore(
        score=max(0.0, min(1.0, float(res.score))),
        status=status_val,
        summary=res.summary[:240],
    )


def _safe_branch_result(raw: Any, label: str) -> BranchResult:
    if isinstance(raw, BaseException):
        return BranchResult(score=0.5, status="unavailable", summary=f"{label} check unavailable")
    if isinstance(raw, BranchResult):
        return raw
    return BranchResult(score=0.5, status="unavailable", summary=f"{label} check unavailable")


async def _gather_evidence(
    *,
    request: Request,
    claims: list[str],
    lang: SupportedLang,
    text: str,
) -> tuple[list[EvidenceItem], list[EvidenceCandidate]]:
    query = claims[0] if claims else text[:200]
    retriever = getattr(request.app.state, "retriever", None)
    stance_clf = getattr(request.app.state, "stance_classifier", None)
    fc_transport = getattr(request.app.state, "factcheck_transport", None)
    news_transport = getattr(request.app.state, "news_transport", None)
    rss_transport = getattr(request.app.state, "rss_transport", None)
    link_transport = getattr(request.app.state, "link_transport", None)
    require_public_dns = bool(getattr(request.app.state, "require_public_dns", True))
    skip_link_http = bool(getattr(request.app.state, "skip_link_http_check", False))

    local_task = (
        asyncio.to_thread(retriever.retrieve, query, 5)
        if retriever is not None
        else asyncio.sleep(0, result=[])
    )
    fc_task = lookup_google_factcheck(query, lang=lang, transport=fc_transport)
    news_task = lookup_allowlisted_news(query, lang=lang, transport=news_transport)
    rss_task = (
        lookup_allowlisted_rss(query, transport=rss_transport)
        if (rss_transport is not None or news_transport is None)
        else asyncio.sleep(0, result=[])
    )

    ev_batches: tuple[Any, ...] = await asyncio.gather(
        local_task, fc_task, news_task, rss_task, return_exceptions=True
    )
    candidates: list[EvidenceCandidate] = []
    for batch in ev_batches:
        if isinstance(batch, list):
            for cand in batch:
                if cand.source_type == "corpus" and cand.similarity < 0.50:
                    continue
                candidates.append(cand)

    deduped = dedupe_candidates(candidates)[:6]
    if not deduped:
        return [], []

    if skip_link_http:
        valid_candidates = deduped
    else:
        checks = await asyncio.gather(
            *[
                validate_evidence_url(
                    c.url,
                    transport=link_transport,
                    require_public_dns=require_public_dns,
                )
                for c in deduped
            ],
            return_exceptions=True,
        )
        valid_candidates = [
            cand
            for cand, chk in zip(deduped, checks, strict=True)
            if not isinstance(chk, BaseException) and chk.ok
        ]

    items: list[EvidenceItem] = []
    retained: list[EvidenceCandidate] = []
    for cand in valid_candidates[:5]:
        ev_text = f"{cand.title} {cand.snippet}".strip()
        stance = (
            stance_clf.classify(
                query,
                ev_text,
                verdict_hint=cand.verdict_hint,
                source_type=cand.source_type,
            )
            if stance_clf is not None
            else "related"
        )
        if stance == "unrelated":
            continue
        retained.append(cand)
        items.append(
            EvidenceItem(
                title=cand.title,
                url=cand.url,
                publisher=cand.publisher,
                date=cand.date,
                stance=stance,
                similarity=cand.similarity,
            )
        )
    return items, retained


async def _gather_reverse_matches(
    request: Request,
    image_bytes: bytes | None,
    dhash: str | None,
) -> list[ReverseImageMatch]:
    if not image_bytes or not dhash:
        return []
    local_phash = getattr(request.app.state, "local_phash", None)
    ext_rev = getattr(request.app.state, "external_reverse_image", None)

    tasks = []
    if local_phash is not None:
        tasks.append(local_phash.search(image_bytes, dhash))
    if ext_rev is not None:
        tasks.append(ext_rev.search(image_bytes, dhash))
    if not tasks:
        return []

    results = await asyncio.gather(*tasks, return_exceptions=True)
    matches: list[ReverseImageMatch] = []
    for res in results:
        if isinstance(res, list):
            matches.extend(res)
    return matches


def _persist_verification(request: Request, resp: VerifyResponse, post_hash: str) -> None:
    session_factory = getattr(request.app.state, "db_session_factory", None)
    if session_factory is None:
        return
    with session_factory() as session:
        rec = VerificationRecord(
            id=resp.verification_id,
            post_hash=post_hash,
            lang=resp.detected_lang,
            score=resp.score,
            band=resp.band,
            model_versions_json=json.dumps(resp.model_versions),
        )
        session.add(rec)
        session.commit()


async def _fetch_image_from_url(
    url: str,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    require_public_dns: bool = True,
) -> bytes | None:
    """Safely download a remote image (SSRF-checked, <= 5s, <= 5 MB, allowed MIME)."""
    current_url = url.strip()
    if not current_url:
        return None
    if require_public_dns and not await asyncio.to_thread(is_safe_public_url, current_url):
        return None

    try:
        async with httpx.AsyncClient(
            timeout=5.0, follow_redirects=False, transport=transport
        ) as client:
            for _ in range(3):
                resp = await client.get(current_url)
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("location", "").strip()
                    if not location:
                        return None
                    current_url = urljoin(current_url, location)
                    if require_public_dns and not await asyncio.to_thread(
                        is_safe_public_url, current_url
                    ):
                        return None
                    continue
                if resp.status_code != 200:
                    return None
                raw = resp.content
                if not raw or len(raw) > settings.max_image_bytes:
                    return None
                ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype and ctype not in settings.allowed_image_mime_types:
                    return None
                with Image.open(BytesIO(raw)) as im:
                    if im.format not in {"JPEG", "PNG", "WEBP"}:
                        return None
                return raw
    except (httpx.HTTPError, OSError, ValueError):
        return None
    return None


@router.post("/verify", response_model=VerifyResponse, dependencies=[Depends(enforce_rate_limit)])
async def verify_post(
    request: Request,
    text: Annotated[str, Form()],
    image: Annotated[UploadFile | None, File()] = None,
    image_url: Annotated[str | None, Form()] = None,
    meta: Annotated[str | None, Form()] = None,
) -> VerifyResponse:
    """Verify a social-media post across parallel text, image, metadata, and evidence branches."""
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

    parsed_meta = VerifyMeta()
    if meta:
        try:
            parsed_meta = VerifyMeta.model_validate(json.loads(meta))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid meta JSON payload.",
            ) from exc

    image_bytes: bytes | None = None
    dhash: str | None = None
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
        if len(raw_bytes) > 0:
            image_bytes = raw_bytes
            dhash = await asyncio.to_thread(compute_dhash, raw_bytes)
    elif image_url:
        fetched = await _fetch_image_from_url(
            image_url,
            settings,
            transport=getattr(request.app.state, "image_transport", None),
            require_public_dns=getattr(request.app.state, "require_public_dns", True),
        )
        if fetched:
            image_bytes = fetched
            dhash = await asyncio.to_thread(compute_dhash, fetched)

    detected_lang = detect_language(normalized_text)
    reason_lang: SupportedLang = parsed_meta.ui_lang or detected_lang
    post_hash = hash_text(normalized_text, settings.hash_salt)
    cache_key = f"{post_hash}:{dhash or 'none'}:{reason_lang}:{parsed_meta.claimed_date or ''}"

    verify_cache = getattr(request.app.state, "verify_cache", None)
    if verify_cache is not None:
        cached = verify_cache.get(cache_key)
        if isinstance(cached, VerifyResponse):
            log_verification_event(
                verification_id=cached.verification_id,
                post_hash=post_hash,
                lang=cached.detected_lang,
                score=cached.score,
                band=cached.band,
                latency_ms=1,
                cache_hit=True,
            )
            return cached

    text_branch = request.app.state.text_branch
    image_branch = request.app.state.image_branch
    consistency_branch = request.app.state.consistency_branch
    metadata_branch = request.app.state.metadata_branch

    claims = extract_claims(normalized_text)
    meta_dict = parsed_meta.model_dump()

    text_task = asyncio.to_thread(
        text_branch.predict, {"text": normalized_text, "lang": detected_lang}
    )
    image_task = asyncio.to_thread(image_branch.predict, {"image_bytes": image_bytes})
    cons_task = asyncio.to_thread(
        consistency_branch.predict, {"text": normalized_text, "image_bytes": image_bytes}
    )
    meta_task = asyncio.to_thread(metadata_branch.predict, {"meta": meta_dict})
    ev_task = _gather_evidence(
        request=request, claims=claims, lang=detected_lang, text=normalized_text
    )
    rev_task = _gather_reverse_matches(request, image_bytes, dhash)

    branch_raw: tuple[Any, ...] = await asyncio.gather(
        text_task, image_task, cons_task, meta_task, ev_task, rev_task, return_exceptions=True
    )
    text_raw, img_raw, cons_raw, meta_raw, ev_raw, rev_raw = branch_raw

    text_res = _safe_branch_result(text_raw, "Text")
    image_res = _safe_branch_result(img_raw, "Image")
    cons_res = _safe_branch_result(cons_raw, "Consistency")
    meta_res = _safe_branch_result(meta_raw, "Metadata")
    if isinstance(ev_raw, tuple) and len(ev_raw) == 2:
        evidence_items, mm_candidates = ev_raw
    else:
        evidence_items, mm_candidates = [], []
    rev_matches: list[ReverseImageMatch] = rev_raw if isinstance(rev_raw, list) else []

    stale_res = evaluate_stale_image(
        claimed_date=parsed_meta.claimed_date,
        exif_date=image_res.features.get("exif_date"),
        matches=rev_matches,
    )

    # Evidence-grounded MM-LLM verifier (controlled by USE_MM_LLM)
    mm_output = await verify_with_mm_llm(
        normalized_text,
        mm_candidates,
        image_bytes=image_res.features.get("clean_bytes") if image_bytes else None,
        image_mime_type="image/png",
        transport=getattr(request.app.state, "gemini_transport", None),
    )

    combined = combine_branch_results(
        text_res=text_res,
        image_res=image_res,
        consistency_res=cons_res,
        metadata_res=meta_res,
        evidence=evidence_items,
        stale_result=stale_res,
        mm_output=mm_output,
    )

    # Generate explanations (SHAP + Grad-CAM + localized plain-language reasons)
    predict_fn = text_res.features.get("predict_credible_fn")
    token_highlights: list[TokenHighlight] = []
    if callable(predict_fn):
        token_highlights = await asyncio.to_thread(explain_text_shap, normalized_text, predict_fn)

    gradcam_png: str | None = None
    gradcam_alt: str | None = None
    if image_bytes is not None:
        gcam = await asyncio.to_thread(generate_gradcam_overlay, image_bytes)
        gradcam_png = gcam.png_base64
        gradcam_alt = gcam.alt_text

    image_compare = (
        ImageComparison(
            earlier_url=stale_res.earliest_match.url,
            source=stale_res.earliest_match.source,
            first_seen_date=stale_res.earliest_match.first_seen_date[:10],
        )
        if stale_res.stale_image_flag and stale_res.earliest_match is not None
        else None
    )

    reasons = build_reasons(
        combined.reason_flags,
        lang=reason_lang,
        details=combined.reason_details,
    )

    explanation = ExplanationData(
        token_highlights=token_highlights,
        gradcam_png_base64=gradcam_png,
        gradcam_alt=gradcam_alt,
        stale_image_flag=stale_res.stale_image_flag,
        image_compare=image_compare,
    )

    retrieval_branch_score = BranchScore(
        score=combined.retrieval_score,
        status="ok",
        summary=combined.retrieval_summary,
    )
    elapsed_ms = max(1, int((time.perf_counter_ns() - start_ns) / 1_000_000))
    ver_id = f"pramaan-{uuid.uuid4().hex[:12]}"

    response = VerifyResponse(
        verification_id=ver_id,
        detected_lang=detected_lang,
        score=combined.score,
        band=combined.band,
        insufficient_evidence=combined.insufficient_evidence,
        branches=BranchesOutput(
            text=_to_branch_score(text_res),
            image=_to_branch_score(image_res),
            consistency=_to_branch_score(cons_res),
            metadata=_to_branch_score(meta_res),
            retrieval=retrieval_branch_score,
        ),
        reasons=reasons,
        evidence=evidence_items,
        explanations=explanation,
        model_versions={
            "pipeline": str(settings.models_config.get("version", "0.1.0")),
            "text": str(settings.models_config.get("text", {}).get("primary", "xlm-roberta-base")),
            "image": str(settings.models_config.get("image", {}).get("forensics", "vit-ela")),
            "retrieval": str(np.asarray([1]).dtype),
        },
        latency_ms=elapsed_ms,
        is_stub=False,
    )

    _persist_verification(request, response, post_hash)
    if verify_cache is not None:
        verify_cache.set(cache_key, response)
    explain_cache = getattr(request.app.state, "explain_cache", None)
    if explain_cache is not None:
        explain_cache.set(ver_id, explanation)

    log_verification_event(
        verification_id=ver_id,
        post_hash=post_hash,
        lang=detected_lang,
        score=response.score,
        band=response.band,
        latency_ms=elapsed_ms,
        cache_hit=False,
    )
    return response


@router.get("/verify/{verification_id}/explain", response_model=ExplanationData)
async def get_explanation(request: Request, verification_id: str) -> ExplanationData:
    """Retrieve cached explanation payload for a verification ID."""
    explain_cache = getattr(request.app.state, "explain_cache", None)
    cached = explain_cache.get(verification_id) if explain_cache is not None else None
    if isinstance(cached, ExplanationData):
        return cached
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Explanation not found or expired.",
    )
