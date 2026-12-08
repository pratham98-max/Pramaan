"""Offline unit tests for scraper parsers, robots guard, pipeline, and sample builder."""

from __future__ import annotations

import csv
from io import BytesIO
from pathlib import Path

import httpx
import respx
from PIL import Image

from ml.common.data_utils import prepare_sample_datasets
from scraper.cli import run_cleaning_pipeline
from scraper.pipeline.annotate_export import (
    cohens_kappa,
    export_annotation_csv,
    import_annotations_to_gold,
)
from scraper.pipeline.dedupe import dedupe_posts
from scraper.pipeline.image_fetch import compute_dhash, download_and_hash_image
from scraper.pipeline.lang_filter import detect_lang, filter_by_language
from scraper.pipeline.pii_hash import hash_author_id, scrub_pii
from scraper.schema import RawPost
from scraper.sources.factcheck_sites import (
    RateLimiter,
    RobotsGuard,
    SiteConfig,
    crawl_site,
    parse_altnews_listing_html,
    parse_boom_listing_html,
    parse_factcheck_article_html,
    parse_vishvas_listing_html,
)
from scraper.sources.mastodon_bluesky import parse_mastodon_statuses
from scraper.sources.reddit import parse_reddit_listing
from scraper.sources.telegram import normalize_public_telegram_message

BOOM_LISTING_HTML = """
<html><body>
  <a href="/fact-check/marathi-flood-claim-01">Story 1</a>
  <a href="/fact-check/marathi-flood-claim-01">Duplicate</a>
  <a href="/about-us">About</a>
</body></html>
"""

BOOM_ARTICLE_HTML = """
<html>
<head>
  <meta property="og:title" content="पुणे येथील जुना पूर व्हिडिओ आजचा म्हणून व्हायरल - खोटे" />
  <meta property="og:description"
        content="संपर्कासाठी user@example.com किंवा +91 9876543210 वर कॉल करू नका." />
  <meta property="og:image" content="https://boom-fixture.invalid/img/flood.jpg" />
  <meta name="author" content="Reporter One" />
  <meta property="article:published_time" content="2025-07-10T10:00:00Z" />
</head>
<body>
  <h1>पुणे येथील जुना पूर व्हिडिओ आजचा म्हणून व्हायरल - खोटे</h1>
</body>
</html>
"""

ALTNEWS_LISTING_HTML = """
<html><body>
  <a href="https://altnews-fixture.invalid/2025/07/old-bridge-video-fact-check/">Story A</a>
  <a href="https://altnews-fixture.invalid/tag/viral/">Tag Link</a>
</body></html>
"""

ALTNEWS_ARTICLE_HTML = """
<html>
<head>
  <meta property="og:title" content="Old bridge collapse clip shared as false recent claim" />
  <meta name="author" content="AltDesk" />
</head>
<body>
  <h1>Old bridge collapse clip shared as false recent claim</h1>
  <p>This video is from 2018 and does not depict recent events.</p>
</body>
</html>
"""


def test_pii_scrub_and_author_hash() -> None:
    cleaned = scrub_pii("Contact test@example.com or +91 98765-43210 @handle", mask_mentions=True)
    assert "test@example.com" not in cleaned
    assert "98765-43210" not in cleaned
    assert "@handle" not in cleaned
    assert "[EMAIL]" in cleaned
    assert "[PHONE]" in cleaned
    assert "[USER]" in cleaned

    h1 = hash_author_id("UserA", salt="s1")
    h2 = hash_author_id(" usera ", salt="s1")
    assert h1 == h2
    assert len(h1) == 64


def test_language_detection_and_filtering() -> None:
    assert detect_lang("पुणे येथे आज पाऊस झाला आहे.") == "mr"
    assert detect_lang("दिल्ली में आज मौसम साफ है।") == "hi"
    assert detect_lang("சென்னையில் இன்று மழை பெய்தது.") == "ta"
    assert detect_lang("কলকাতায় আজ বৃষ্টি হয়েছে।") == "bn"
    assert detect_lang("Fact check on viral claim.") == "en"
    assert detect_lang("123") == "unk"

    posts = [
        RawPost(
            url="https://a.invalid/1",
            platform="t",
            text="पुणे येथे आज पाऊस झाला आहे.",
            author_hash="a" * 16,
        ),
        RawPost(url="https://a.invalid/2", platform="t", text="12345", author_hash="b" * 16),
    ]
    filtered = filter_by_language(posts)
    assert len(filtered) == 1
    assert filtered[0].lang == "mr"


def test_minhash_dedupe_removes_near_duplicates() -> None:
    p1 = RawPost(
        url="https://x.invalid/1",
        platform="boom",
        lang="en",
        text="Old flood photo from Chennai falsely shared as recent Pune floods today.",
        author_hash="a" * 16,
    )
    p2 = RawPost(
        url="https://x.invalid/2",
        platform="alt",
        lang="en",
        text="Old flood photo from Chennai falsely shared as recent Pune floods today!",
        author_hash="b" * 16,
    )
    p3 = RawPost(
        url="https://x.invalid/3",
        platform="alt",
        lang="en",
        text="Official railway timetable update published for commuter routes.",
        author_hash="c" * 16,
    )
    deduped = dedupe_posts([p1, p2, p3], similarity_threshold=0.80)
    assert len(deduped) == 2
    assert deduped[0].url == "https://x.invalid/1"
    assert deduped[1].url == "https://x.invalid/3"


def test_html_parsers_and_robots_blocking() -> None:
    boom_urls = parse_boom_listing_html(
        BOOM_LISTING_HTML, "https://boom-fixture.invalid/fact-check"
    )
    assert boom_urls == ["https://boom-fixture.invalid/fact-check/marathi-flood-claim-01"]

    alt_urls = parse_altnews_listing_html(ALTNEWS_LISTING_HTML, "https://altnews-fixture.invalid/")
    assert alt_urls == ["https://altnews-fixture.invalid/2025/07/old-bridge-video-fact-check/"]

    post = parse_factcheck_article_html(
        BOOM_ARTICLE_HTML,
        url=boom_urls[0],
        platform="boom_marathi",
        default_lang="mr",
    )
    assert post is not None
    assert post.lang == "mr"
    assert "user@example.com" not in post.text
    assert "9876543210" not in post.text
    assert post.verdict_hint == "खोटे"
    assert post.image_urls == ["https://boom-fixture.invalid/img/flood.jpg"]

    guard = RobotsGuard()
    guard.load_robots("https://boom-fixture.invalid/", "User-agent: *\nDisallow: /private/\n")
    assert guard.can_fetch("https://boom-fixture.invalid/fact-check/item") is True
    assert guard.can_fetch("https://boom-fixture.invalid/private/secret") is False


@respx.mock
def test_crawl_site_with_mocked_http(tmp_path: Path) -> None:
    respx.get("https://boom-fixture.invalid/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nAllow: /\n")
    )
    respx.get("https://boom-fixture.invalid/fact-check").mock(
        return_value=httpx.Response(200, text=BOOM_LISTING_HTML)
    )
    respx.get("https://boom-fixture.invalid/fact-check/marathi-flood-claim-01").mock(
        return_value=httpx.Response(200, text=BOOM_ARTICLE_HTML)
    )
    respx.get("https://altnews-fixture.invalid/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nAllow: /\n")
    )
    respx.get("https://altnews-fixture.invalid/").mock(
        return_value=httpx.Response(200, text=ALTNEWS_LISTING_HTML)
    )
    respx.get("https://altnews-fixture.invalid/2025/07/old-bridge-video-fact-check/").mock(
        return_value=httpx.Response(200, text=ALTNEWS_ARTICLE_HTML)
    )

    class _NoSleepLimiter(RateLimiter):
        def wait(self, url: str) -> None:
            return None

    boom_site = SiteConfig(
        platform="boom_marathi",
        listing_url="https://boom-fixture.invalid/fact-check",
        default_lang="mr",
        listing_parser=parse_boom_listing_html,
    )
    alt_site = SiteConfig(
        platform="alt_news",
        listing_url="https://altnews-fixture.invalid/",
        default_lang="en",
        listing_parser=parse_altnews_listing_html,
    )

    with httpx.Client() as client:
        posts = crawl_site(boom_site, client=client, rate_limiter=_NoSleepLimiter())
        posts.extend(crawl_site(alt_site, client=client, rate_limiter=_NoSleepLimiter()))

    cleaned = run_cleaning_pipeline(posts)
    assert len(cleaned) == 2

    csv_path = tmp_path / "annotate.csv"
    written = export_annotation_csv(cleaned, csv_path)
    assert written == 2

    # Simulate annotation and round-trip into gold JSONL
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    rows[0]["label"] = "misleading"
    rows[0]["image_reused"] = "y"
    rows[1]["label"] = "misleading"
    rows[1]["image_reused"] = "n"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    gold_path = tmp_path / "gold.jsonl"
    gold_count = import_annotations_to_gold(csv_path, gold_path)
    assert gold_count == 2


def test_cohens_kappa_and_social_adapters(tmp_path: Path) -> None:
    kappa = cohens_kappa(
        ["credible", "misleading", "misleading", "credible"],
        ["credible", "misleading", "misleading", "credible"],
    )
    assert kappa == 1.0

    reddit_posts = parse_reddit_listing(
        {
            "data": {
                "children": [
                    {
                        "data": {
                            "title": "Fact check claim in Pune",
                            "selftext": "पुणे येथे पाऊस झाला आहे",
                            "permalink": "/r/pune/comments/abc/test/",
                            "author": "redditor1",
                            "created_utc": 1700000000,
                        }
                    }
                ]
            }
        }
    )
    assert len(reddit_posts) == 1
    assert reddit_posts[0].platform == "reddit"

    tg_post = normalize_public_telegram_message(
        channel="@public_news",
        message_id=42,
        text="Official civic notice issued for commuter trains today.",
    )
    assert tg_post is not None
    assert tg_post.url == "https://t.me/public_news/42"

    masto = parse_mastodon_statuses(
        [
            {
                "visibility": "public",
                "content": "<p>Verified civic update from public timeline.</p>",
                "url": "https://mastodon.invalid/@u/1",
                "account": {"acct": "u"},
                "media_attachments": [],
            }
        ]
    )
    assert len(masto) == 1

    # dHash & SSRF guard
    img = Image.new("RGB", (32, 32), color=(40, 90, 160))
    buf = BytesIO()
    img.save(buf, format="PNG")
    assert len(compute_dhash(buf.getvalue())) == 16
    assert download_and_hash_image("http://127.0.0.1/img.png", tmp_path / "x.png") is None

    # Smoke-test sample generator
    sample_file = prepare_sample_datasets(tmp_path / "samples")
    assert sample_file.exists()
    assert len(sample_file.read_text(encoding="utf-8").splitlines()) == 10


def test_parse_vishvas_listing_and_crawl_error_resilience() -> None:
    html = (
        '<a href="/marathi/viral/fact-check-test-claim-123/">Claim</a>'
        '<a href="/marathi/author/editor/">Author</a>'
    )
    urls = parse_vishvas_listing_html(html, "https://vishvas-fixture.invalid/marathi/")
    assert urls == ["https://vishvas-fixture.invalid/marathi/viral/fact-check-test-claim-123/"]

    def _fail_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("DNS failed")

    class _NoSleepLimiter(RateLimiter):
        def wait(self, url: str) -> None:
            return None

    site = SiteConfig(
        platform="vishvas_marathi",
        listing_url="https://unreachable.invalid/marathi/",
        default_lang="mr",
        listing_parser=parse_vishvas_listing_html,
    )
    with httpx.Client(transport=httpx.MockTransport(_fail_handler)) as client:
        assert crawl_site(site, client=client, rate_limiter=_NoSleepLimiter()) == []
