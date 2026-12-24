"""Bearer-token protected admin review endpoints for feedback queue."""

from __future__ import annotations

import hmac
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import update

from apps.api.core.config import get_settings, is_placeholder
from apps.api.db.models import FeedbackRecord

router = APIRouter(prefix="/v1/admin", tags=["admin"])


class AdminFeedbackItem(BaseModel):
    """Serialized feedback entry for admin review."""

    id: str
    verification_id: str
    user_label: str
    note: str | None
    status: str
    reviewer: str | None


class ReviewActionRequest(BaseModel):
    """Payload to approve or reject a feedback item."""

    status: Literal["approved", "rejected"]
    reviewer: str = Field(default="admin", min_length=1, max_length=64)


def require_admin_bearer(authorization: str | None = Header(default=None)) -> str:
    """Validate Authorization: Bearer <ADMIN_BEARER_TOKEN>."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token."
        )
    token = authorization[7:].strip()
    expected = get_settings().admin_bearer_token
    # The example token is public, so it opens nothing. Bytes: a non-ASCII string raises.
    if is_placeholder(expected) or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid admin token.")
    return token


@router.get(
    "/feedback",
    response_model=list[AdminFeedbackItem],
    dependencies=[Depends(require_admin_bearer)],
)
async def list_feedback(
    request: Request,
    status_filter: str | None = None,
) -> list[AdminFeedbackItem]:
    """List submitted feedback items (optionally filtered by status)."""
    session_factory = getattr(request.app.state, "db_session_factory", None)
    if session_factory is None:
        return []
    with session_factory() as session:
        query = session.query(FeedbackRecord)
        if status_filter:
            query = query.filter(FeedbackRecord.status == status_filter)
        rows = query.order_by(FeedbackRecord.created_at.desc()).limit(100).all()
    return [
        AdminFeedbackItem(
            id=r.id,
            verification_id=r.verification_id,
            user_label=r.user_label,
            note=r.note,
            status=r.status,
            reviewer=r.reviewer,
        )
        for r in rows
    ]


@router.post(
    "/feedback/{feedback_id}/review",
    response_model=AdminFeedbackItem,
    dependencies=[Depends(require_admin_bearer)],
)
async def review_feedback(
    request: Request,
    feedback_id: str,
    body: ReviewActionRequest,
) -> AdminFeedbackItem:
    """Approve or reject a pending feedback item."""
    session_factory = getattr(request.app.state, "db_session_factory", None)
    if session_factory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable.",
        )
    with session_factory() as session:
        # One conditional UPDATE, so two admins at once cannot both pass a "still pending" check.
        changed = session.execute(
            update(FeedbackRecord)
            .where(FeedbackRecord.id == feedback_id, FeedbackRecord.status == "pending")
            .values(status=body.status, reviewer=body.reviewer)
        )
        session.commit()
        row = session.get(FeedbackRecord, feedback_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback not found.")
        if getattr(changed, "rowcount", 0) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Feedback was already reviewed."
            )
        return AdminFeedbackItem(
            id=row.id,
            verification_id=row.verification_id,
            user_label=row.user_label,
            note=row.note,
            status=row.status,
            reviewer=row.reviewer,
        )
