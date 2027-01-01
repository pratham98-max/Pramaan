"""Pydantic v2 request and response schemas (source of truth for API & extension types)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

SupportedLang = Literal["en", "mr", "hi", "ta", "bn"]
VerdictBand = Literal["credible", "likely_credible", "uncertain", "likely_false", "false"]
BranchStatus = Literal["ok", "skipped", "unavailable"]
ReasonIcon = Literal["match", "mismatch", "clock", "source", "image"]
EvidenceStance = Literal["supports", "contradicts", "related", "unrelated"]
FeedbackLabel = Literal["credible", "misleading", "uncertain"]


class VerifyMeta(BaseModel):
    """Optional post metadata extracted by the extension or entered manually."""

    source_url: str | None = Field(default=None, max_length=2048)
    author: str | None = Field(default=None, max_length=200)
    claimed_date: str | None = Field(default=None, max_length=64)
    platform: str | None = Field(default=None, max_length=64)
    ui_lang: SupportedLang | None = None


class BranchScore(BaseModel):
    """Output summary from a single verification branch."""

    score: float = Field(ge=0.0, le=1.0)
    status: BranchStatus
    summary: str = Field(min_length=1, max_length=240)


class BranchesOutput(BaseModel):
    """All five verification branches returned by the pipeline."""

    text: BranchScore
    image: BranchScore
    consistency: BranchScore
    metadata: BranchScore
    retrieval: BranchScore


class ReasonItem(BaseModel):
    """Plain-language explanation bullet shown on the main result view."""

    id: str
    icon: ReasonIcon
    text: str = Field(min_length=1, max_length=160)
    detail: str | None = Field(default=None, max_length=500)


class EvidenceItem(BaseModel):
    """Allowlisted, link-checked credible source item."""

    title: str = Field(min_length=1, max_length=300)
    url: HttpUrl
    publisher: str = Field(min_length=1, max_length=120)
    date: str = Field(min_length=1, max_length=64)
    stance: EvidenceStance
    similarity: float = Field(ge=0.0, le=1.0)


class TokenHighlight(BaseModel):
    """Token-level text attribution span for SHAP/LIME rendering."""

    token: str
    weight: float = Field(ge=-1.0, le=1.0)
    start: int = Field(ge=0)
    end: int = Field(ge=0)


class ImageComparison(BaseModel):
    """Earlier-seen image match for stale/out-of-context image inspection."""

    earlier_url: HttpUrl
    source: str
    first_seen_date: str


class ExplanationData(BaseModel):
    """Detailed explanation payload revealed in the 'Why?' view."""

    token_highlights: list[TokenHighlight] = Field(default_factory=list)
    gradcam_png_base64: str | None = None
    gradcam_alt: str | None = None
    stale_image_flag: bool = False
    image_compare: ImageComparison | None = None


class WikipediaNote(BaseModel):
    """One sentence copied from Wikipedia, for the reader to compare. It never moves the score."""

    title: str
    url: HttpUrl
    date: str
    sentence: str
    translation: str = Field(description="By AI, in `lang`; empty for English or when it failed")
    lang: SupportedLang = Field(description="The reader's language when the post was checked")


class VerifyResponse(BaseModel):
    """Response schema for POST /v1/verify (PRD FR2)."""

    verification_id: str
    detected_lang: SupportedLang
    score: int = Field(ge=0, le=100)
    band: VerdictBand
    insufficient_evidence: bool = False
    branches: BranchesOutput
    reasons: list[ReasonItem] = Field(min_length=1, max_length=5)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    explanations: ExplanationData = Field(default_factory=ExplanationData)
    image_text: str | None = Field(
        default=None, description="Words read from the picture and checked, for a post without text"
    )
    wikipedia: WikipediaNote | None = Field(
        default=None, description="Only for a claim that no fact-checker's rating decided"
    )
    model_versions: dict[str, str]
    latency_ms: int = Field(ge=0)
    is_stub: bool = True


class HealthResponse(BaseModel):
    """Response schema for GET /health."""

    status: Literal["ok"]
    version: str
    models_loaded: bool
    use_mm_llm: bool


class FeedbackRequest(BaseModel):
    """Request schema for POST /v1/feedback."""

    verification_id: str = Field(min_length=1, max_length=128)
    user_label: FeedbackLabel
    note: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    """Response schema for POST /v1/feedback."""

    feedback_id: str
    status: Literal["pending"]
