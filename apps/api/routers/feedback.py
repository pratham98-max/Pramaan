"""User feedback submission endpoint (PRD Flow C & FR7)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status

from apps.api.core.rate_limit import enforce_rate_limit
from apps.api.db.models import FeedbackRecord, VerificationRecord
from apps.api.schemas.verify import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/v1", tags=["feedback"])


@router.post(
    "/feedback", response_model=FeedbackResponse, dependencies=[Depends(enforce_rate_limit)]
)
async def submit_feedback(request: Request, payload: FeedbackRequest) -> FeedbackResponse:
    """Persist a user verdict correction into the pending review queue."""
    session_factory = getattr(request.app.state, "db_session_factory", None)
    if session_factory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable.",
        )

    fb_id = f"fb-{uuid.uuid4().hex[:12]}"
    with session_factory() as session:
        # A result shown but not saved (database error) is still in the explain cache.
        shown = getattr(request.app.state, "explain_cache", None)
        if session.get(VerificationRecord, payload.verification_id) is None and (
            shown is None or shown.get(payload.verification_id) is None
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found."
            )
        record = FeedbackRecord(
            id=fb_id,
            verification_id=payload.verification_id,
            user_label=payload.user_label,
            note=payload.note,
            status="pending",
        )
        session.add(record)
        session.commit()

    return FeedbackResponse(feedback_id=fb_id, status="pending")
