"""Build the local index of fact-checked images used by the "old image reused" check.

For each FactDrill image already downloaded by `python -m ml.consistency.factdrill_pairs`, store
its 64-bit dHash with the fact-check's link and publish date. A post whose image matches one of
these, and whose claimed date is more than `stale_days` later, is flagged STALE_IMAGE. FactDrill
ends in 2020, so newer viral AI images come from the committed list `retrieval/ai_images.jsonl`.

Run: python -m retrieval.image_index   -> retrieval/index/image_hashes.jsonl
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from apps.api.evidence.link_check import is_allowlisted_url
from apps.api.evidence.reverse_image import is_low_information
from ml.consistency.factdrill_pairs import image_url
from ml.image.ela import compute_dhash
from retrieval.factdrill import DATE

FACTDRILL = Path("data/raw/factdrill")
IMAGES = Path("data/raw/clip_eval/images")
# Viral AI images, each matched by eye to the fact-check it links to. Hashes only, no pictures.
AI_IMAGES = Path("retrieval/ai_images.jsonl")
OUT = Path("retrieval/index/image_hashes.jsonl")


def index_entry(row: dict[str, str], image_dir: Path) -> dict[str, str] | None:
    """One index entry for a FactDrill row whose image was downloaded, else None.

    Skipped: no downloaded image, no publish date, a link outside the evidence allowlist (the
    extension opens it; with a blank article_link the fallback is the claimant's own post), or a
    blank image (a flat image hashes to all zeros, or nearly, and would match every other flat
    image; ERROR_ANALYSIS EA-01).
    """
    url = image_url(row)
    link = row.get("article_link") or row.get("link", "")
    date = DATE.search(row.get("publish_date", ""))
    if not (url and link.startswith("http") and is_allowlisted_url(link) and date):
        return None
    path = image_dir / f"{hashlib.sha256(url.encode()).hexdigest()[:12]}.png"
    if not path.exists():
        return None
    dhash = compute_dhash(path.read_bytes())
    if is_low_information(dhash):
        return None
    return {
        "dhash": dhash,
        "url": link,
        "source": row.get("website", "FactDrill"),
        "first_seen_date": "-".join(date.groups()[::-1]),
    }


def ai_entries(path: Path) -> list[dict[str, str]]:
    """The hand-picked AI images, without any whose link is outside the evidence allowlist."""
    entries = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]
    return [entry for entry in entries if is_allowlisted_url(entry["url"])]


def main() -> None:
    """Write retrieval/index/image_hashes.jsonl from the downloaded FactDrill images."""
    import openpyxl

    entries: list[dict[str, str]] = []
    for path in sorted(FACTDRILL.glob("*.xlsx")):
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        rows = book.active.iter_rows(values_only=True)
        header = [str(h) for h in next(rows, ())]
        for values in rows:
            row = {k: str(v).strip() for k, v in zip(header, values, strict=False) if v}
            if entry := index_entry(row, IMAGES):
                entries.append(entry)
        book.close()
    if entries:  # without FactDrill images write_index keeps the old index
        entries += ai_entries(AI_IMAGES)
    write_index(entries, OUT)
    print(f"Indexed {len(entries)} fact-checked images in {OUT}")


def write_index(entries: list[dict[str, str]], out: Path) -> None:
    """Replace `out` in one step, so a running API never reads half a file; never with nothing."""
    if not entries:
        raise SystemExit(f"No images to index; kept {out} as it was")
    out.parent.mkdir(parents=True, exist_ok=True)
    # A unique name, so two builds never write the same temporary file.
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=out.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(e) + "\n" for e in entries))
    os.replace(tmp, out)


if __name__ == "__main__":
    main()
