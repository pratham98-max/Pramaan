"""FastAPI application factory and lifespan configuration."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.core.config import get_settings
from apps.api.routers import health, verify


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load configuration and model handles once at startup."""
    settings = get_settings()
    app.state.settings = settings
    # Phase 0 stub has no heavy model weights; later phases load HF/FAISS artifacts here.
    app.state.models_loaded = True
    yield
    app.state.models_loaded = False


def create_app() -> FastAPI:
    """Create and configure the Pramaan FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Pramaan API",
        version=str(settings.models_config.get("version", "0.1.0-stub")),
        description="Multilingual multimodal misinformation verification backend.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"^(chrome-extension://.*|http://(localhost|127\.0\.0\.1)(:\d+)?)$",
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(verify.router)
    return app


app = create_app()
