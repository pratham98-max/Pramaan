"""Runtime fusion combiner aggregating branch signals, evidence, and stale-image flags."""

from __future__ import annotations

from dataclasses import dataclass

from apps.api.branches.base import BranchResult
from apps.api.evidence.reverse_image import StaleImageResult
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
) -> CombinedVerdict:
    """Combine parallel branch outputs and validated evidence into a calibrated verdict."""
    supports_cnt = sum(1 for ev in evidence if ev.stance == "supports")
    contradicts_cnt = sum(1 for ev in evidence if ev.stance == "contradicts")
    related_cnt = sum(1 for ev in evidence if ev.stance == "related")
    allowlisted_source = bool(metadata_res.features.get("allowlisted_source"))

    mm_cleared = bool(
        mm_output is not None
        and mm_output.supported == "insufficient"
        and mm_output.confidence >= 0.8
        and contradicts_cnt > 0
        and len(evidence) > 0
    )
    effective_contradicts = 0 if mm_cleared else contradicts_cnt

    if effective_contradicts > 0 and effective_contradicts >= supports_cnt:
        retrieval_score = max(0.08, 0.25 - 0.05 * effective_contradicts)
        retrieval_weight = 0.35
        retrieval_summary = f"Contradicted by {effective_contradicts} allowlisted source(s)"
    elif supports_cnt > 0:
        retrieval_score = min(0.95, 0.78 + 0.06 * supports_cnt)
        retrieval_weight = 0.35
        retrieval_summary = f"Supported by {supports_cnt} allowlisted source(s)"
    elif related_cnt > 0 and not mm_cleared:
        retrieval_score = 0.58
        retrieval_weight = 0.30
        retrieval_summary = f"Related context in {related_cnt} source(s)"
    else:
        retrieval_score = 0.50
        retrieval_weight = 0.10
        retrieval_summary = "No matching allowlisted evidence found"

    metadata_weight = 0.25 if (allowlisted_source and len(evidence) == 0) else 0.10
    weighted_sum = 0.0
    total_w = 0.0
    components: list[tuple[float, float, str]] = [
        (text_res.score, 0.35, text_res.status),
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

    mm_ai_or_morph = bool(
        mm_output is not None and mm_output.image_assessment in {"ai_generated", "manipulated"}
    )
    mm_mismatch = bool(mm_output is not None and mm_output.image_assessment == "mismatch")

    if mm_output is not None:
        if (
            mm_output.supported == "supported"
            and mm_output.confidence >= 0.7
            and effective_contradicts == 0
            and not mm_ai_or_morph
            and not mm_mismatch
        ):
            p_credible = max(p_credible, 0.5 * p_credible + 0.5 * mm_output.confidence)
        elif mm_output.supported == "contradicted" and mm_output.confidence >= 0.7:
            p_credible = min(p_credible, 0.35)

    if mm_ai_or_morph:
        p_credible = min(p_credible, 0.32)
    elif mm_mismatch:
        p_credible = min(p_credible, 0.38)

    if stale_result.stale_image_flag:
        p_credible = min(p_credible, 0.28)
    if effective_contradicts > 0 and effective_contradicts >= supports_cnt:
        p_credible = min(p_credible, 0.30)

    insufficient = (
        (len(evidence) == 0 or mm_cleared)
        and not stale_result.stale_image_flag
        and not mm_ai_or_morph
    )

    flags: list[str] = []
    details: dict[str, str] = {}

    if stale_result.stale_image_flag:
        flags.append("STALE_IMAGE")
        if stale_result.earliest_seen_date and stale_result.days_older is not None:
            details["STALE_IMAGE"] = (
                f"Earliest appearance dated {stale_result.earliest_seen_date} "
                f"({stale_result.days_older} days before claimed date)."
            )
    if effective_contradicts > 0:
        flags.append("CONTRADICTING_SOURCES")
    elif supports_cnt > 0:
        flags.append("SUPPORTING_SOURCES")
    elif len(evidence) == 0 or mm_cleared:
        if allowlisted_source and not stale_result.stale_image_flag and not mm_ai_or_morph:
            flags.append("ALLOWLISTED_PUBLISHER")
        flags.append("NO_SUPPORTING_SOURCES")

    if (consistency_res.status == "ok" and consistency_res.features.get("low_clip_sim")) or (
        mm_mismatch
    ):
        flags.append("LOW_CLIP_SIM")
        if mm_output is not None and mm_output.image_finding:
            details["LOW_CLIP_SIM"] = mm_output.image_finding[:500]
    if (image_res.status == "ok" and image_res.features.get("manipulation_flag")) or mm_ai_or_morph:
        flags.append("IMAGE_MANIPULATION")
        if mm_output is not None and mm_output.image_finding:
            details["IMAGE_MANIPULATION"] = mm_output.image_finding[:500]

    if text_res.status == "ok":
        suppressed_risk = (supports_cnt > 0 or allowlisted_source) and text_res.score > 0.25
        if text_res.score <= 0.42 and not suppressed_risk:
            flags.append("TEXT_RISK")
        elif text_res.score >= 0.68:
            flags.append("TEXT_CREDIBLE")

    prelim_score, _ = score_to_band(p_credible, insufficient_evidence=insufficient)
    if mm_output is not None:
        if mm_output.rationale.strip():
            flags.append("MM_LLM_VERIFIED")
            details["MM_LLM_VERIFIED"] = mm_output.rationale[:500]
        if detect_classifier_disagreement(prelim_score, mm_output):
            flags.append("MM_LLM_DISAGREEMENT")
            insufficient = True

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
