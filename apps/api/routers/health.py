"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from apps.api.core.config import get_settings
from apps.api.schemas.verify import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    """Return service health and startup model status."""
    settings = get_settings()
    models_loaded = bool(getattr(request.app.state, "models_loaded", False))
    version = str(settings.models_config.get("version", "0.1.0-stub"))
    return HealthResponse(
        status="ok",
        version=version,
        models_loaded=models_loaded,
        use_mm_llm=settings.use_mm_llm,
    )
