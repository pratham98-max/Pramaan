"""Polite fact-check site crawler honouring robots.txt and rate limits."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from scraper.pipeline.lang_filter import detect_lang
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost

logger = logging.getLogger(__name__)

USER_AGENT = "PramaanResearchBot/0.1 (+https://github.com/pramaan)"
DEFAULT_DELAY_SECONDS = 1.5


class _MetaAndTextParser(HTMLParser):
    """Lightweight HTML parser extracting meta tags, links, images, and text blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.links: list[str] = []
        self.images: list[str] = []
        self.title_parts: list[str] = []
        self.heading_parts: list[str] = []
        self.paragraphs: list[str] = []
        self._in_title = False
        self._in_h1 = False
        self._in_p = False
        self._current_p: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "").strip()
            if key and content:
                self.meta[key] = content
        elif tag == "a" and attr_map.get("href"):
            self.links.append(attr_map["href"])
        elif tag == "img" and attr_map.get("src"):
            self.images.append(attr_map["src"])
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
        elif tag == "p":
            self._in_p = True
            self._current_p = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False
        elif tag == "p" and self._in_p:
            self._in_p = False
            joined = " ".join("".join(self._current_p).split())
            if joined:
                self.paragraphs.append(joined)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.heading_parts.append(data)
        if self._in_p:
            self._current_p.append(data)


def _parse_html(html: str) -> _MetaAndTextParser:
    parser = _MetaAndTextParser()
    parser.feed(html)
    parser.close()
    return parser


def _extract_verdict_hint(text: str) -> str | None:
    lowered = text.lower()
    verdict_tokens = (
        "false",
        "fake",
        "misleading",
        "altered",
        "out of context",
        "true",
        "खोटे",
        "दिशाभूल",
    )
    for token in verdict_tokens:
        if token in lowered:
            return token
    return None


def parse_boom_listing_html(html: str, base_url: str) -> list[str]:
    """Extract article URLs from a BOOM-style listing page HTML."""
    parsed = _parse_html(html)
    urls: list[str] = []
    seen: set[str] = set()
    for href in parsed.links:
        full = urljoin(base_url, href)
        if "/fact-check/" in full and full not in seen:
            seen.add(full)
            urls.append(full)
    return urls


def parse_altnews_listing_html(html: str, base_url: str) -> list[str]:
    """Extract article URLs from an Alt News-style listing page HTML."""
    parsed = _parse_html(html)
    urls: list[str] = []
    seen: set[str] = set()
    base_host = urlparse(base_url).netloc
    skip_tokens = (
        "/tag/",
        "/category/",
        "/author/",
        "/page/",
        "/type/",
        "/hindi/",
        "/topics/",
        "/about",
        "/contact",
        "/donate",
    )
    for href in parsed.links:
        full = urljoin(base_url, href)
        p = urlparse(full)
        stripped_path = p.path.strip("/")
        if (
            p.netloc == base_host
            and p.path.count("/") >= 2
            and len(stripped_path) >= 12
            and full not in seen
            and not any(skip in p.path for skip in skip_tokens)
        ):
            seen.add(full)
            urls.append(full)
    return urls


def parse_vishvas_listing_html(html: str, base_url: str) -> list[str]:
    """Extract fact-check article URLs from a Vishvas News listing page HTML."""
    parsed = _parse_html(html)
    urls: list[str] = []
    seen: set[str] = set()
    base_host = urlparse(base_url).netloc
    for href in parsed.links:
        full = urljoin(base_url, href)
        p = urlparse(full)
        if p.netloc == base_host and "/fact-check-" in p.path and full not in seen:
            seen.add(full)
            urls.append(full)
    return urls


def parse_factcheck_article_html(
    html: str,
    url: str,
    platform: str,
    default_lang: str = "unk",
) -> RawPost | None:
    """Parse a fact-check article HTML page into a PII-scrubbed RawPost.

    Args:
        html: Raw HTML response body.
        url: Canonical article URL.
        platform: Source slug (e.g. 'boom_live', 'alt_news').
        default_lang: Fallback language code if script detection returns 'unk'.

    Returns:
        RawPost instance or None if no usable claim/headline text is found.
    """
    parsed = _parse_html(html)
    headline = " ".join("".join(parsed.heading_parts).split()) or parsed.meta.get("og:title", "")
    summary = parsed.meta.get("og:description", "") or (
        parsed.paragraphs[0] if parsed.paragraphs else ""
    )
    combined = scrub_pii(f"{headline}. {summary}".strip(" ."))
    if len(combined) < 10:
        return None

    lang = detect_lang(combined)
    if lang == "unk":
        lang = default_lang

    image_candidates: list[str] = []
    og_image = parsed.meta.get("og:image")
    if og_image:
        image_candidates.append(urljoin(url, og_image))
    for img_src in parsed.images[:3]:
        resolved = urljoin(url, img_src)
        if resolved not in image_candidates:
            image_candidates.append(resolved)

    author_raw = parsed.meta.get("author", platform)
    timestamp = parsed.meta.get("article:published_time") or parsed.meta.get("date")
    verdict_hint = _extract_verdict_hint(f"{headline} {summary}")

    return RawPost(
        url=url,
        platform=platform,
        lang=lang,
        text=combined[:5000],
        image_urls=image_candidates,
        timestamp=timestamp,
        author_hash=hash_author_id(author_raw),
        verdict_hint=verdict_hint,
    )


@dataclass(frozen=True)
class SiteConfig:
    """Configuration for a supported fact-check site."""

    platform: str
    listing_url: str
    default_lang: str
    listing_parser: Callable[[str, str], list[str]]


DEFAULT_SITES: dict[str, SiteConfig] = {
    "boom_marathi": SiteConfig(
        platform="boom_marathi",
        listing_url="https://marathi.boomlive.in/fact-check",
        default_lang="mr",
        listing_parser=parse_boom_listing_html,
    ),
    "vishvas_marathi": SiteConfig(
        platform="vishvas_marathi",
        listing_url="https://www.vishvasnews.com/marathi/",
        default_lang="mr",
        listing_parser=parse_vishvas_listing_html,
    ),
    "vishvas_hindi": SiteConfig(
        platform="vishvas_hindi",
        listing_url="https://www.vishvasnews.com/hindi/",
        default_lang="hi",
        listing_parser=parse_vishvas_listing_html,
    ),
    "alt_news": SiteConfig(
        platform="alt_news",
        listing_url="https://www.altnews.in/type/fact-check/",
        default_lang="en",
        listing_parser=parse_altnews_listing_html,
    ),
}


class RobotsGuard:
    """Caches and evaluates robots.txt rules per host."""

    def __init__(self, user_agent: str = USER_AGENT) -> None:
        self._user_agent = user_agent
        self._parsers: dict[str, RobotFileParser] = {}

    def load_robots(self, base_url: str, robots_txt: str) -> None:
        """Load robots.txt content directly (useful for offline unit tests)."""
        host = urlparse(base_url).netloc
        rp = RobotFileParser()
        rp.parse(robots_txt.splitlines())
        self._parsers[host] = rp

    def can_fetch(self, url: str, client: httpx.Client | None = None) -> bool:
        """Return True if robots.txt allows fetching `url` for our user agent."""
        parsed = urlparse(url)
        host = parsed.netloc
        if host not in self._parsers:
            robots_url = f"{parsed.scheme}://{host}/robots.txt"
            rp = RobotFileParser()
            if client is not None:
                try:
                    resp = client.get(robots_url)
                    if resp.status_code == 200:
                        rp.parse(resp.text.splitlines())
                    else:
                        rp.parse(["User-agent: *", "Allow: /"])
                except httpx.HTTPError:
                    rp.parse(["User-agent: *", "Allow: /"])
            else:
                rp.parse(["User-agent: *", "Allow: /"])
            self._parsers[host] = rp
        return self._parsers[host].can_fetch(self._user_agent, url)


class RateLimiter:
    """Enforces a minimum per-domain delay between HTTP requests."""

    def __init__(self, delay_seconds: float = DEFAULT_DELAY_SECONDS) -> None:
        self.delay_seconds = max(1.5, delay_seconds)
        self._last_hit: dict[str, float] = {}

    def wait(self, url: str) -> None:
        """Sleep if the last request to the same host was too recent."""
        host = urlparse(url).netloc
        now = time.monotonic()
        prev = self._last_hit.get(host)
        if prev is not None:
            elapsed = now - prev
            if elapsed < self.delay_seconds:
                time.sleep(self.delay_seconds - elapsed)
        self._last_hit[host] = time.monotonic()


def crawl_site(
    site: SiteConfig,
    max_items: int = 25,
    client: httpx.Client | None = None,
    robots: RobotsGuard | None = None,
    rate_limiter: RateLimiter | None = None,
) -> list[RawPost]:
    """Crawl public fact-check articles from a single SiteConfig politely.

    Args:
        site: Site configuration describing listing URL and parser.
        max_items: Maximum number of articles to fetch.
        client: Optional httpx.Client for dependency injection.
        robots: Optional RobotsGuard instance.
        rate_limiter: Optional RateLimiter instance (>= 1.5s delay).

    Returns:
        List of parsed RawPost records.
    """
    owns_client = client is None
    http = client or httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=10.0,
        follow_redirects=True,
    )
    guard = robots or RobotsGuard()
    limiter = rate_limiter or RateLimiter()
    results: list[RawPost] = []

    try:
        if not guard.can_fetch(site.listing_url, http):
            return []
        limiter.wait(site.listing_url)
        try:
            listing_resp = http.get(site.listing_url)
        except httpx.HTTPError as exc:
            logger.warning("Failed to fetch listing %s: %s", site.listing_url, exc)
            return []
        if listing_resp.status_code != 200:
            return []
        article_urls = site.listing_parser(listing_resp.text, site.listing_url)[:max_items]
        for article_url in article_urls:
            if not guard.can_fetch(article_url, http):
                continue
            limiter.wait(article_url)
            try:
                resp = http.get(article_url)
            except httpx.HTTPError as exc:
                logger.warning("Failed to fetch article %s: %s", article_url, exc)
                continue
            if resp.status_code != 200:
                continue
            post = parse_factcheck_article_html(
                resp.text,
                url=article_url,
                platform=site.platform,
                default_lang=site.default_lang,
            )
            if post is not None:
                results.append(post)
    finally:
        if owns_client:
            http.close()

    return results
