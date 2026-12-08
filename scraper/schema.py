"""Data schemas and JSONL I/O helpers for the offline Pramaan scraper."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

GoldLabel = Literal["credible", "misleading", "unverifiable"]
AllowedLang = Literal["mr", "hi", "ta", "bn", "en"]


class RawPost(BaseModel):
    """Schema for raw scraped items stored in data/raw/*.jsonl."""

    url: str = Field(min_length=1, max_length=2048)
    platform: str = Field(min_length=1, max_length=64)
    fetched_at: str = Field(
        default_factory=lambda: datetime.now(tz=UTC).isoformat(),
    )
    lang: str = Field(default="unk", max_length=16)
    text: str = Field(min_length=1, max_length=5000)
    image_urls: list[str] = Field(default_factory=list)
    timestamp: str | None = None
    author_hash: str = Field(min_length=16, max_length=128)
    verdict_hint: str | None = Field(default=None, max_length=120)


class GoldItem(BaseModel):
    """Schema for adjudicated gold items stored in data/gold/*.jsonl."""

    id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=5000)
    lang: AllowedLang
    label: GoldLabel
    source: str = Field(min_length=1, max_length=64)
    image_reused: bool | None = None
    url: str | None = Field(default=None, max_length=2048)


def write_jsonl(path: Path, items: list[RawPost] | list[GoldItem]) -> int:
    """Write Pydantic records to a UTF-8 JSONL file and return count written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for item in items:
            fh.write(item.model_dump_json() + "\n")
    return len(items)


def read_raw_jsonl(path: Path) -> list[RawPost]:
    """Read RawPost items from a UTF-8 JSONL file."""
    records: list[RawPost] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                records.append(RawPost.model_validate_json(stripped))
    return records
