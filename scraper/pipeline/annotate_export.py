"""Annotation sheet CSV export, Cohen's kappa agreement, and gold JSONL builder."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from scraper.schema import AllowedLang, GoldItem, GoldLabel, RawPost, write_jsonl

CSV_COLUMNS = [
    "id",
    "lang",
    "platform",
    "text",
    "claimed_date",
    "url",
    "verdict_hint",
    "image_url",
    "label",
    "image_reused",
    "notes",
]

VALID_LABELS: frozenset[str] = frozenset({"credible", "misleading", "unverifiable"})
VALID_LANGS: frozenset[str] = frozenset({"mr", "hi", "ta", "bn", "en"})


def _as_text(cell: str) -> str:
    """The cell with a quote in front if a spreadsheet would run it, or if it has one already."""
    return f"'{cell}" if cell.startswith(("=", "+", "-", "@", "\t", "\r", "'")) else cell


def _from_text(cell: str) -> str:
    """Undo `_as_text`."""
    return cell.removeprefix("'")


def make_item_id(url: str, text: str) -> str:
    """Generate a deterministic short ID from URL and text."""
    digest = hashlib.sha256(f"{url}|{text}".encode()).hexdigest()
    return f"pramaan-{digest[:12]}"


def export_annotation_csv(posts: list[RawPost], csv_path: Path) -> int:
    """Export cleaned RawPost records into a CSV template for two-annotator labelling.

    Args:
        posts: Deduplicated, language-filtered, PII-scrubbed RawPost records.
        csv_path: Destination CSV path.

    Returns:
        Number of rows written.
    """
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for post in posts:
            writer.writerow(
                {
                    "id": make_item_id(post.url, post.text),
                    "lang": post.lang,
                    "platform": post.platform,
                    "text": _as_text(post.text),
                    "claimed_date": _as_text(post.timestamp or ""),
                    "url": _as_text(post.url),
                    "verdict_hint": _as_text(post.verdict_hint or ""),
                    "image_url": _as_text(post.image_urls[0]) if post.image_urls else "",
                    "label": "",
                    "image_reused": "",
                    "notes": "",
                }
            )
    return len(posts)


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float:
    """Compute unweighted Cohen's kappa inter-annotator agreement.

    Args:
        labels_a: Labels from annotator A.
        labels_b: Labels from annotator B (same length as labels_a).

    Returns:
        Kappa score in [-1.0, 1.0]. Raises ValueError on mismatched/empty inputs.
    """
    if not labels_a or len(labels_a) != len(labels_b):
        raise ValueError("Label lists must be non-empty and of equal length.")

    n = len(labels_a)
    observed = sum(1 for a, b in zip(labels_a, labels_b, strict=True) if a == b) / n
    categories = sorted(set(labels_a) | set(labels_b))
    expected = sum((labels_a.count(cat) / n) * (labels_b.count(cat) / n) for cat in categories)
    if expected >= 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return (observed - expected) / (1.0 - expected)


def import_annotations_to_gold(csv_path: Path, gold_jsonl_path: Path) -> int:
    """Convert adjudicated annotation CSV rows into data/gold/*.jsonl.

    Args:
        csv_path: Annotated CSV with `label` in {credible, misleading, unverifiable}.
        gold_jsonl_path: Destination JSONL path.

    Returns:
        Number of valid GoldItem records written.
    """
    items: list[GoldItem] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_label = (row.get("label") or "").strip().lower()
            raw_lang = (row.get("lang") or "").strip().lower()
            if raw_label not in VALID_LABELS or raw_lang not in VALID_LANGS:
                continue
            reused_raw = (row.get("image_reused") or "").strip().lower()
            reused: bool | None = (
                True if reused_raw in {"y", "yes", "true", "1"} else False if reused_raw else None
            )
            label: GoldLabel = raw_label  # type: ignore[assignment]
            lang: AllowedLang = raw_lang  # type: ignore[assignment]
            items.append(
                GoldItem(
                    id=row["id"].strip(),
                    text=_from_text(row["text"].strip()),
                    lang=lang,
                    label=label,
                    source=row.get("platform", "factcheck").strip() or "factcheck",
                    image_reused=reused,
                    url=_from_text(row.get("url", "").strip()) or None,
                )
            )
    return write_jsonl(gold_jsonl_path, items)
