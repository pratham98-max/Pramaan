"""Runtime score calibration and evidence-gated verdict banding for apps/api."""

from __future__ import annotations

from apps.api.core.config import get_settings
from apps.api.schemas.verify import VerdictBand


def score_to_band(
    p_credible: float,
    insufficient_evidence: bool = False,
) -> tuple[int, VerdictBand]:
    """Map calibrated credibility probability in [0, 1] to (0-100 score, VerdictBand).

    Enforces `uncertain_score_cap` from `config/thresholds.yaml` when evidence is insufficient.
    """
    settings = get_settings()
    cfg = settings.thresholds_config
    clamped = max(0.0, min(1.0, p_credible))
    score = int(round(100.0 * clamped))

    gate = cfg.get("evidence_gate", {})
    uncertain_cap = int(gate.get("uncertain_score_cap", 59)) if isinstance(gate, dict) else 59
    if insufficient_evidence:
        return min(score, uncertain_cap), "uncertain"

    bands_cfg = cfg.get("bands", {})
    defaults: dict[VerdictBand, tuple[int, int]] = {
        "credible": (80, 100),
        "likely_credible": (60, 79),
        "uncertain": (40, 59),
        "likely_false": (20, 39),
        "false": (0, 19),
    }
    ordered: tuple[VerdictBand, ...] = (
        "credible",
        "likely_credible",
        "uncertain",
        "likely_false",
        "false",
    )
    for band in ordered:
        b = bands_cfg.get(band, {}) if isinstance(bands_cfg, dict) else {}
        low = int(b.get("min", defaults[band][0]))
        high = int(b.get("max", defaults[band][1]))
        if low <= score <= high:
            return score, band
    return score, "uncertain"
