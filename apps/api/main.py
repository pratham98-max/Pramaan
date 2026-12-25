"""FastAPI application factory and lifespan loading models and stores once at startup."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from apps.api.branches.consistency import load_consistency_branch
from apps.api.branches.image import ImageBranch
from apps.api.branches.metadata import MetadataBranch
from apps.api.branches.text import TextBranch
from apps.api.core.body_limit import LimitBodySize, RefuseOtherSites
from apps.api.core.cache import TTLLRUCache
from apps.api.core.config import get_settings
from apps.api.core.rate_limit import SlidingWindowRateLimiter
from apps.api.db.session import init_db
from apps.api.evidence.retrieve import LocalCorpusRetriever
from apps.api.evidence.reverse_image import ExternalReverseImageBackend, LocalPHashBackend
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.routers import admin, feedback, health, verify
from retrieval.build_index import VectorIndex
from retrieval.embed import HashingDenseEmbedder, SentenceTransformerEmbedder

logger = logging.getLogger(__name__)

ORIGIN_REGEX = r"^(chrome-extension://.*|http://(localhost|127\.0\.0\.1)(:\d+)?)$"


def load_retriever(index_dir: Path, min_similarity: float) -> LocalCorpusRetriever:
    """Load the index with the embedder that built it.

    Args:
        index_dir: folder holding docs.jsonl, vectors.npz and index_meta.json.
        min_similarity: measured cut-off for the model embedder (hashing keeps 0.50).

    Returns:
        A retriever. It is empty when the index, or the model that built it, is missing.
    """
    has_index = (index_dir / "docs.jsonl").exists() and (index_dir / "vectors.npz").exists()
    meta_path = index_dir / "index_meta.json"
    name = "unknown"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        name = str(meta.get("embedder", "hashing"))
        if has_index and name != "hashing":
            # A local folder, or a model id already in the Hugging Face cache; never a download.
            model = SentenceTransformerEmbedder(name, local_files_only=not Path(name).is_dir())
            return LocalCorpusRetriever(VectorIndex.load(index_dir), model, min_similarity)
    except Exception as exc:  # start with the fallback rather than not at all
        logger.warning("evidence index not loaded (embedder: %s): %s", name, exc)
        has_index = False  # its vectors cannot be searched with another embedder
    embedder = HashingDenseEmbedder()
    if has_index:
        return LocalCorpusRetriever(VectorIndex.load(index_dir), embedder)
    empty = np.zeros((0, embedder.dim), dtype=np.float32)
    return LocalCorpusRetriever(VectorIndex(empty, []), embedder)


def load_feed(index_dir: Path, retriever: LocalCorpusRetriever) -> LocalCorpusRetriever | None:
    """Google's fact-check file (retrieval.factcheck_feed), or None when it was not built."""
    meta_path = index_dir / "index_meta.json"
    if not meta_path.exists():
        return None
    try:
        built_with = json.loads(meta_path.read_text(encoding="utf-8"))["embedder"]
        if Path(built_with).name != retriever.version:
            raise ValueError(f"built with {built_with}, but {retriever.version} is loaded")
        return retriever.same_model(VectorIndex.load(index_dir))
    except Exception as exc:  # start without it rather than not at all
        logger.warning("fact-check file not loaded: %s", exc)
        return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize DB, branches, retrieval index, caches, and rate limiter once at startup."""
    settings = get_settings()
    settings.check_production()
    app.state.settings = settings

    engine, session_factory = init_db(settings.database_url)
    app.state.db_engine = engine
    app.state.db_session_factory = session_factory

    style_dir = settings.models_config.get("text", {}).get("model_dir", "models/style_xlmr")
    app.state.text_branch = TextBranch(model_dir=Path(style_dir))
    app.state.image_branch = ImageBranch()
    app.state.consistency_branch = load_consistency_branch(
        settings.models_config, settings.thresholds_config
    )
    app.state.metadata_branch = MetadataBranch()
    app.state.stance_classifier = LexicalStanceClassifier()

    retrieval_cfg = settings.thresholds_config.get("retrieval", {})
    app.state.retriever = load_retriever(
        Path("retrieval/index"), float(retrieval_cfg.get("min_similarity", 0.50))
    )

    app.state.feed_retriever = load_feed(Path("retrieval/index/feed"), app.state.retriever)

    phash_index = Path("retrieval/index/image_hashes.jsonl")
    app.state.local_phash = LocalPHashBackend(phash_index if phash_index.exists() else None)
    app.state.external_reverse_image = ExternalReverseImageBackend()

    app.state.verify_cache = TTLLRUCache(maxsize=256, ttl_seconds=86400)
    app.state.explain_cache = TTLLRUCache(maxsize=256, ttl_seconds=86400)
    app.state.rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
    # A 20-megapixel photo needs about 0.7 GB while it is checked.
    app.state.image_slots = asyncio.Semaphore(2)
    app.state.require_public_dns = True
    app.state.models_loaded = True

    yield

    app.state.models_loaded = False
    engine.dispose()


async def _invalid_request(_: Request, exc: Exception) -> JSONResponse:
    """422 without the input: FastAPI repeats it, and some input cannot be written as JSON."""
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in errors]
    return JSONResponse({"detail": detail}, 422)


def create_app() -> FastAPI:
    """Create and configure the Pramaan FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Pramaan API",
        version=str(settings.models_config.get("version", "0.1.0")),
        description="Multilingual multimodal misinformation verification backend.",
        lifespan=lifespan,
    )

    app.add_exception_handler(RequestValidationError, _invalid_request)

    # One image and its text fields; the fields have their own, smaller limits.
    app.add_middleware(LimitBodySize, max_bytes=settings.max_image_bytes + 1024 * 1024)
    app.add_middleware(
        RefuseOtherSites, origins=settings.cors_origin_list, origin_regex=ORIGIN_REGEX
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=ORIGIN_REGEX,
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
