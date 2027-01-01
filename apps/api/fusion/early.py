"""Runtime fusion combiner aggregating branch signals, evidence, and stale-image flags."""

from __future__ import annotations

from dataclasses import dataclass

from apps.api.branches.base import BranchResult
from apps.api.core.lang import SupportedLang
from apps.api.evidence.reverse_image import StaleImageResult
from apps.api.explain.reasons import reason_detail
from apps.api.fusion.calibrate import score_to_band
from apps.api.llm.mm_verifier import MMVerifierOutput, detect_classifier_disagreement
from apps.api.schemas.verify import EvidenceItem, VerdictBand


@dataclass(frozen=True)
class CombinedVerdict:
    """Aggregated verdict score, band, evidence gate flag, and explanation flag codes."""

    score: int
    band: VerdictBand
    insufficient_evidence: bool
    retrieval_score: float
    retrieval_summary: str
    reason_flags: list[str]
    reason_details: dict[str, str]


def combine_branch_results(
    *,
    text_res: BranchResult,
    image_res: BranchResult,
    consistency_res: BranchResult,
    metadata_res: BranchResult,
    evidence: list[EvidenceItem],
    stale_result: StaleImageResult,
    mm_output: MMVerifierOutput | None = None,
    mm_failed: bool = False,
    unjudged_rating: bool = False,
    evidence_complete: bool = True,
    missing_text: str | None = None,
    lang: SupportedLang = "en",
) -> CombinedVerdict:
    """Combine parallel branch outputs and validated evidence into a rule-based verdict.

    `lang` is the reader's language, for the details; `evidence_complete` is False when a search
    for ratings failed. `missing_text` is the reason why there was no text to check, only a picture.
    """
    supports_cnt = sum(1 for ev in evidence if ev.stance == "supports")
    contradicts_cnt = sum(1 for ev in evidence if ev.stance == "contradicts")
    related_cnt = sum(1 for ev in evidence if ev.stance == "related")
    allowlisted_source = bool(metadata_res.features.get("allowlisted_source"))

    disputed = supports_cnt > 0 and contradicts_cnt > 0
    refuted = contradicts_cnt > 0 and not disputed

    if refuted:
        retrieval_score = max(0.08, 0.25 - 0.05 * contradicts_cnt)
        retrieval_weight = 0.35
        retrieval_summary = f"Contradicted by {contradicts_cnt} allowlisted source(s)"
    elif supports_cnt > 0 and not disputed:
        retrieval_score = min(0.95, 0.78 + 0.06 * supports_cnt)
        retrieval_weight = 0.35
        retrieval_summary = f"Supported by {supports_cnt} allowlisted source(s)"
    else:  # "related" alone says nothing about the claim: scored like no evidence
        retrieval_score = 0.50
        retrieval_weight = 0.10
        retrieval_summary = (
            "Fact-checker ratings disagree"
            if disputed
            else (
                f"Related context in {related_cnt} source(s), not judged"
                if related_cnt > 0
                else "No matching allowlisted evidence found"
            )
        )

    unjudged = supports_cnt + contradicts_cnt == 0
    metadata_weight = 0.25 if (allowlisted_source and unjudged) else 0.10
    weighted_sum = 0.0
    total_w = 0.0
    components: list[tuple[float, float, str]] = [
        # Writing style is experimental (macro-F1 0.58, chance 0.50): shown, never scored.
        (text_res.score, 0.0, text_res.status),
        (image_res.score, 0.15, image_res.status),
        (consistency_res.score, 0.15, consistency_res.status),
        (metadata_res.score, metadata_weight, metadata_res.status),
        (retrieval_score, retrieval_weight, "ok"),
    ]
    for val, weight, status in components:
        if status == "ok":
            weighted_sum += val * weight
            total_w += weight

    p_credible = (weighted_sum / total_w) if total_w > 0 else 0.5

    # A bad image does not make news that fact-checkers confirm misleading: uncertain at most.
    news_supported = supports_cnt > 0 and contradicts_cnt == 0
    # The file's own "made with AI" label beats a look at the picture, and works without the AI.
    ai_label = image_res.features.get("ai_label")
    assessment = ai_label or (mm_output.image_assessment if mm_output is not None else "none")
    mm_ai_or_morph = assessment in {"ai_generated", "manipulated"}
    mm_mismatch = bool(mm_output is not None and mm_output.image_matches_caption is False)

    if mm_output is not None:
        if (
            mm_output.supported == "supported"
            and mm_output.confidence >= 0.7
            and contradicts_cnt == 0
            and not mm_ai_or_morph
            and not mm_mismatch
        ):
            p_credible = max(p_credible, 0.5 * p_credible + 0.5 * mm_output.confidence)
        elif (
            mm_output.supported == "contradicted"
            and mm_output.confidence >= 0.7
            and not news_supported
        ):
            p_credible = min(p_credible, 0.35)

    # Only an earlier copy online proves the photo older than the post. The camera's date does not:
    # an ordinary phone photo with a true caption is often posted weeks later (ADR-0020).
    seen_earlier = stale_result.stale_image_flag and stale_result.earliest_match is not None
    if news_supported and (mm_ai_or_morph or mm_mismatch or seen_earlier):
        p_credible = min(p_credible, 0.50)
    elif seen_earlier:
        p_credible = min(p_credible, 0.28)
    if refuted:
        p_credible = min(p_credible, 0.30)

    insufficient = (unjudged or disputed) and not seen_earlier

    flags: list[str] = []
    details: dict[str, str] = {}

    if stale_result.stale_image_flag:
        code = "STALE_IMAGE" if seen_earlier else "OLD_CAMERA_DATE"
        flags.append(code)
        if stale_result.earliest_seen_date and stale_result.days_older is not None:
            details[code] = reason_detail(
                "earliest" if seen_earlier else "camera_date",
                lang,
                date=stale_result.earliest_seen_date,
                days=stale_result.days_older,
            )
    if disputed:
        flags.append("SOURCES_DISAGREE")
    elif contradicts_cnt > 0:
        flags.append("CONTRADICTING_SOURCES")
    elif supports_cnt > 0:
        flags.append("REAL_NEWS_FAKE_IMAGE" if mm_ai_or_morph else "SUPPORTING_SOURCES")
    elif missing_text:  # nothing was searched, so "no fact-check found" would be wrong
        flags.append(missing_text)
        if missing_text == "NO_TEXT_IN_IMAGE":
            details[missing_text] = reason_detail("type_the_text", lang)
        if related_cnt > 0:  # found by the picture itself
            flags.append("RELATED_FACTCHECKS")
        if not evidence_complete:
            flags.append("SEARCH_UNAVAILABLE")
    elif unjudged:
        if allowlisted_source and not seen_earlier and not mm_ai_or_morph:
            flags.append("ALLOWLISTED_PUBLISHER")
        if related_cnt > 0:
            flags.append("RELATED_FACTCHECKS")
        if not evidence_complete:
            flags.append("SEARCH_UNAVAILABLE")
        elif related_cnt == 0:
            flags.append("NO_SUPPORTING_SOURCES")

    if stale_result.days_older is None and stale_result.earliest_match is not None:
        flags.append("PHOTO_SEEN_BEFORE")  # said, never scored: the post gives no date to compare
        details["PHOTO_SEEN_BEFORE"] = reason_detail("old_photo", lang)

    if mm_failed or (unjudged_rating and unjudged):  # a rating that decided needs no second one
        flags.append("AI_CHECK_UNAVAILABLE")
        if mm_failed and image_res.status == "ok":
            details["AI_CHECK_UNAVAILABLE"] = reason_detail("image_not_checked", lang)
    if mm_ai_or_morph:
        code = "AI_IMAGE" if assessment == "ai_generated" else "IMAGE_MANIPULATION"
        flags.append(code)
        if ai_label:
            details[code] = reason_detail("ai_label", lang)
        elif mm_output is not None and mm_output.image_finding:
            details[code] = mm_output.image_finding
    elif image_res.status == "ok" and image_res.features.get("manipulation_flag"):
        flags.append("IMAGE_MANIPULATION")
    elif assessment in {"authentic", "unclear"} and not seen_earlier:
        clean = assessment == "authentic"
        flags.append("NO_AI_SIGNS" if clean else "AI_CHECK_UNCLEAR")
    if (consistency_res.status == "ok" and consistency_res.features.get("low_clip_sim")) or (
        mm_mismatch
    ):
        flags.append("LOW_CLIP_SIM")
        if mm_mismatch and mm_output is not None and mm_output.caption_finding:
            details["LOW_CLIP_SIM"] = mm_output.caption_finding

    prelim_score, _ = score_to_band(p_credible, insufficient_evidence=insufficient)
    if mm_output is not None:
        # First, because it explains the verdict and only five reasons are shown.
        if detect_classifier_disagreement(prelim_score, mm_output):
            flags.append("MM_LLM_DISAGREEMENT")
            # Fact-checkers decide, and so does an old photo, which the AI is never told about:
            # the AI disagreeing with them is said, not obeyed.
            decided = refuted or news_supported or seen_earlier
            insufficient = insufficient or not decided
        if mm_output.rationale.strip():
            code = "MM_LLM_VERIFIED" if evidence else "MM_LLM_NO_SOURCES"
            flags.append(code)
            by = f" (Checked by {mm_output.answered_by})" if mm_output.answered_by else ""
            details[code] = mm_output.rationale[: 500 - len(by)] + by

    final_score, final_band = score_to_band(p_credible, insufficient_evidence=insufficient)
    return CombinedVerdict(
        score=final_score,
        band=final_band,
        insufficient_evidence=insufficient,
        retrieval_score=round(retrieval_score, 4),
        retrieval_summary=retrieval_summary,
        reason_flags=flags,
        reason_details=details,
    )
