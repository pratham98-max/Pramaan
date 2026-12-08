"""Privacy-safe structured JSON logging (never logs raw post text, URLs, or secrets)."""

from __future__ import annotations

import json
import logging
from typing import Any


def get_logger(name: str = "pramaan.api") -> logging.Logger:
    """Return configured logger instance."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def log_verification_event(
    *,
    verification_id: str,
    post_hash: str,
    lang: str,
    score: int,
    band: str,
    latency_ms: int,
    cache_hit: bool,
) -> None:
    """Emit a structured JSON log record containing hashes and metrics only."""
    payload: dict[str, Any] = {
        "event": "verify_complete",
        "verification_id": verification_id,
        "post_hash": post_hash,
        "lang": lang,
        "score": score,
        "band": band,
        "latency_ms": latency_ms,
        "cache_hit": cache_hit,
    }
    get_logger().info(json.dumps(payload))
