"""FastAPI application factory and lifespan loading models and stores once at startup."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.branches.consistency import ConsistencyBranch
from apps.api.branches.image import ImageBranch
from apps.api.branches.metadata import MetadataBranch
from apps.api.branches.text import TextBranch
from apps.api.core.cache import TTLLRUCache
from apps.api.core.config import get_settings
from apps.api.core.rate_limit import SlidingWindowRateLimiter
from apps.api.db.session import init_db
from apps.api.evidence.retrieve import LocalCorpusRetriever
from apps.api.evidence.reverse_image import ExternalReverseImageBackend, LocalPHashBackend
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.routers import admin, feedback, health, verify
from retrieval.build_index import VectorIndex
from retrieval.embed import HashingDenseEmbedder


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize DB, branches, retrieval index, caches, and rate limiter once at startup."""
    settings = get_settings()
    app.state.settings = settings

    engine, session_factory = init_db(settings.database_url)
    app.state.db_engine = engine
    app.state.db_session_factory = session_factory

    app.state.text_branch = TextBranch()
    app.state.image_branch = ImageBranch()
    app.state.consistency_branch = ConsistencyBranch()
    app.state.metadata_branch = MetadataBranch()
    app.state.stance_classifier = LexicalStanceClassifier()

    embedder = HashingDenseEmbedder()
    index_dir = Path("retrieval/index")
    if (index_dir / "docs.jsonl").exists() and (index_dir / "vectors.npz").exists():
        index = VectorIndex.load(index_dir)
    else:
        index = VectorIndex(np.zeros((0, embedder.dim), dtype=np.float32), [])
    app.state.retriever = LocalCorpusRetriever(index, embedder)

    phash_index = Path("retrieval/index/image_hashes.jsonl")
    app.state.local_phash = LocalPHashBackend(phash_index if phash_index.exists() else None)
    app.state.external_reverse_image = ExternalReverseImageBackend()

    app.state.verify_cache = TTLLRUCache(maxsize=256, ttl_seconds=86400)
    app.state.explain_cache = TTLLRUCache(maxsize=256, ttl_seconds=86400)
    app.state.rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)
    app.state.require_public_dns = True
    app.state.models_loaded = True

    yield

    app.state.models_loaded = False
    engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the Pramaan FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Pramaan API",
        version=str(settings.models_config.get("version", "0.1.0")),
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
    app.include_router(feedback.router)
    app.include_router(admin.router)
    return app


app = create_app()
