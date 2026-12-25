"""Offline CLI pipeline: crawl -> lang_filter -> dedupe -> export annotation CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

from apps.api.core.config import get_settings, is_placeholder
from scraper.pipeline.annotate_export import export_annotation_csv
from scraper.pipeline.dedupe import dedupe_posts
from scraper.pipeline.lang_filter import filter_by_language
from scraper.schema import RawPost, read_raw_jsonl, write_jsonl
from scraper.sources.factcheck_sites import DEFAULT_SITES, crawl_site


def run_cleaning_pipeline(posts: list[RawPost]) -> list[RawPost]:
    """Apply language filtering and MinHash deduplication to raw scraped posts."""
    filtered = filter_by_language(posts)
    return dedupe_posts(filtered)


def main() -> None:
    """CLI entrypoint for offline fact-check scraping and annotation sheet generation."""
    parser = argparse.ArgumentParser(description="Pramaan offline dataset scraper")
    parser.add_argument(
        "--sites",
        nargs="+",
        default=list(DEFAULT_SITES.keys()),
        choices=list(DEFAULT_SITES.keys()),
        help="Fact-check sites to crawl",
    )
    parser.add_argument("--max-items", type=int, default=25, help="Max articles per site")
    parser.add_argument(
        "--raw-out",
        type=Path,
        default=Path("data/raw/factcheck_raw.jsonl"),
        help="Output raw JSONL path",
    )
    parser.add_argument(
        "--csv-out",
        type=Path,
        default=Path("data/interim/annotation_sheet.csv"),
        help="Output annotation CSV path",
    )
    parser.add_argument(
        "--from-raw",
        type=Path,
        default=None,
        help="Skip network crawl and clean an existing raw JSONL file instead",
    )
    args = parser.parse_args()

    if args.from_raw is not None:
        raw_posts = read_raw_jsonl(args.from_raw)
    else:
        if is_placeholder(get_settings().hash_salt):  # also loads .env, which hash_author_id needs
            parser.error("set your own HASH_SALT in .env: author names are hashed with it")
        raw_posts = []
        for site_key in args.sites:
            raw_posts.extend(crawl_site(DEFAULT_SITES[site_key], max_items=args.max_items))
        write_jsonl(args.raw_out, raw_posts)

    cleaned = run_cleaning_pipeline(raw_posts)
    count = export_annotation_csv(cleaned, args.csv_out)
    print(f"Processed {len(raw_posts)} raw -> {count} cleaned items written to {args.csv_out}")


if __name__ == "__main__":
    main()
