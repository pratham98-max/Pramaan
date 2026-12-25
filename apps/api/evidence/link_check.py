"""SSRF-safe allowlisted link validator, URL normalizer, and HTTP 200 checker."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx

from apps.api.core.config import get_settings
from apps.api.core.security import is_safe_public_url

TRACKING_PARAMS = frozenset(
    {
        "fbclid",
        "gclid",
        "igshid",
        "mc_cid",
        "mc_eid",
        "ref",
        "ref_src",
        "si",
    }
)
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
USER_AGENT = "PramaanBot/1.0 (+https://github.com/pratham98-max/Pramaan)"


@dataclass(frozen=True)
class LinkCheckResult:
    """Result of validating an evidence URL against allowlist, SSRF guard, and HTTP status."""

    ok: bool
    status_code: int | None
    final_url: str
    domain: str
    reason: str


def get_allowlisted_domains(
    groups: tuple[str, ...] = ("fact_checkers", "news_outlets"),
) -> set[str]:
    """Read allowlisted fact-checker and news domains from config/sources.yaml."""
    settings = get_settings()
    allowlist = settings.sources_config.get("allowlist", {})
    domains: set[str] = set()
    if not isinstance(allowlist, dict):
        return domains
    for group in groups:
        entries = allowlist.get(group, [])
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and entry.get("domain"):
                    domains.add(str(entry["domain"]).strip().lower())
    return domains


def is_allowlisted_url(url: str, allowlist: set[str] | None = None) -> bool:
    """Return True if URL's hostname matches or is a subdomain of an allowlisted domain."""
    # A browser reads "https://evil.example\\@boomlive.in" as evil.example; urlparse does not.
    if re.search(r"[\\\s\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    if not host or parsed.scheme not in ("http", "https") or "@" in parsed.netloc:
        return False
    domains = allowlist if allowlist is not None else get_allowlisted_domains()
    return any(host == dom or host.endswith(f".{dom}") for dom in domains)


def strip_tracking_params(url: str) -> str:
    """Remove UTM and common social-media tracking query parameters from URL."""
    parsed = urlparse(url)
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            urlencode(kept_params),
            "",
        )
    )


async def validate_evidence_url(
    url: str,
    *,
    allowlist: set[str] | None = None,
    timeout: float = 5.0,
    transport: httpx.AsyncBaseTransport | None = None,
    require_public_dns: bool = True,
    accept_forbidden: bool = False,
) -> LinkCheckResult:
    """Verify an evidence URL is allowlisted, SSRF-safe, and returns HTTP 200.

    Args:
        url: Candidate source URL.
        allowlist: Optional override set of allowlisted root domains.
        timeout: HTTP timeout in seconds (default 5.0 per AGENTS.md §6).
        transport: Optional httpx transport for offline/mocked testing.
        require_public_dns: When True, verifies DNS resolution is non-private/loopback.
        accept_forbidden: When True, a 403 counts as a live page (site blocks bots).

    Returns:
        LinkCheckResult detailing acceptance or drop reason.
    """
    cleaned_url = strip_tracking_params(url.strip())
    domain = (urlparse(cleaned_url).hostname or "").lower()
    domains = allowlist if allowlist is not None else get_allowlisted_domains()

    if not is_allowlisted_url(cleaned_url, domains):
        return LinkCheckResult(False, None, cleaned_url, domain, "domain_not_allowlisted")
    if require_public_dns and not await asyncio.to_thread(is_safe_public_url, cleaned_url):
        return LinkCheckResult(False, None, cleaned_url, domain, "ssrf_blocked")

    current_url = cleaned_url
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"User-Agent": USER_AGENT},  # some sites answer 403 to an unnamed client
        ) as client:
            for _ in range(4):
                resp = await client.head(current_url)
                if resp.status_code in {403, 405}:
                    async with client.stream("GET", current_url) as resp:
                        pass  # the status and headers are enough: do not read the page
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("location", "")
                    if not location:
                        return LinkCheckResult(
                            False, resp.status_code, current_url, domain, "empty_redirect"
                        )
                    next_url = strip_tracking_params(urljoin(current_url, location))
                    if not is_allowlisted_url(next_url, domains):
                        return LinkCheckResult(
                            False, resp.status_code, next_url, domain, "redirect_not_allowlisted"
                        )
                    if require_public_dns and not await asyncio.to_thread(
                        is_safe_public_url, next_url
                    ):
                        return LinkCheckResult(
                            False, resp.status_code, next_url, domain, "redirect_ssrf_blocked"
                        )
                    current_url = next_url
                    domain = (urlparse(current_url).hostname or "").lower()
                    continue

                content_len = int(resp.headers.get("content-length", "0") or "0")
                if content_len > MAX_RESPONSE_BYTES:
                    return LinkCheckResult(
                        False, resp.status_code, current_url, domain, "payload_too_large"
                    )
                if resp.status_code == 200:
                    return LinkCheckResult(True, 200, current_url, domain, "ok")
                if resp.status_code == 403 and accept_forbidden:
                    # The site answered but blocks automated checks; the page itself is not
                    # missing. Only for links a fact-check database gave us (see verify.py).
                    return LinkCheckResult(True, 403, current_url, domain, "forbidden_accepted")
                return LinkCheckResult(
                    False, resp.status_code, current_url, domain, "non_200_status"
                )
    except (httpx.HTTPError, ValueError):
        return LinkCheckResult(False, None, current_url, domain, "http_error")

    return LinkCheckResult(False, None, current_url, domain, "too_many_redirects")
