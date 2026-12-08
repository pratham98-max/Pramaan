"""Metadata rule branch implementing the Branch protocol."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from apps.api.branches.base import BranchResult
from apps.api.core.config import get_settings

_SHORTENERS = frozenset({"bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy"})


def _load_allowlisted_domains() -> set[str]:
    allowlist = get_settings().sources_config.get("allowlist", {})
    domains: set[str] = set()
    if isinstance(allowlist, dict):
        for group in ("fact_checkers", "news_outlets"):
            for entry in allowlist.get(group, []):
                if isinstance(entry, dict) and entry.get("domain"):
                    domains.add(str(entry["domain"]).strip().lower())
    return domains


class MetadataBranch:
    """Evaluates source domain reputation, URL patterns, and timestamp metadata."""

    def __init__(self) -> None:
        self._allowlist = _load_allowlisted_domains()

    def predict(self, inputs: dict[str, Any]) -> BranchResult:
        """Compute credibility score from optional post metadata."""
        meta = inputs.get("meta") or {}
        source_url = str(meta.get("source_url") or "").strip()
        claimed_date = str(meta.get("claimed_date") or "").strip() or None

        score = 0.55
        allowlisted_source = False
        shortener_flag = False

        if source_url:
            host = (urlparse(source_url).hostname or "").lower()
            if any(host == d or host.endswith(f".{d}") for d in self._allowlist):
                score = 0.85
                allowlisted_source = True
            elif host in _SHORTENERS:
                score = 0.35
                shortener_flag = True

        summary = (
            "Published on allowlisted credible domain"
            if allowlisted_source
            else (
                "Shortened URL pattern reduces trust"
                if shortener_flag
                else "Standard post metadata"
            )
        )
        return BranchResult(
            score=round(score, 4),
            status="ok",
            summary=summary,
            features={
                "allowlisted_source": allowlisted_source,
                "shortener_flag": shortener_flag,
                "claimed_date": claimed_date,
            },
        )
