"""Synthetic out-of-context (OOC) caption-image pair generator for Phase 4 fusion."""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from ml.common.seed import set_seed


@dataclass(frozen=True)
class SourceMediaItem:
    """Verified caption + image record belonging to an event or date."""

    id: str
    text: str
    image_path: str
    lang: str
    event_id: str
    date: str = ""


@dataclass(frozen=True)
class SyntheticPair:
    """Training pair where label=0 is original context and label=1 is synthetic OOC."""

    pair_id: str
    text: str
    image_path: str
    lang: str
    label: int
    original_event_id: str
    image_event_id: str

    def to_json(self) -> str:
        """Serialize pair to JSON line."""
        return json.dumps(asdict(self), ensure_ascii=False)


def generate_ooc_pairs(
    items: list[SourceMediaItem],
    seed: int = 42,
    ooc_per_item: int = 1,
) -> list[SyntheticPair]:
    """Create balanced in-context (0) and synthetic out-of-context (1) pairs.

    Each out-of-context positive pairs a caption with an image from a distinct event_id.
    """
    if len({item.event_id for item in items}) < 2:
        raise ValueError("Need at least 2 distinct event_id values to synthesize OOC pairs.")

    set_seed(seed)
    rng = random.Random(seed)
    pairs: list[SyntheticPair] = []

    for item in items:
        pairs.append(
            SyntheticPair(
                pair_id=f"{item.id}-in",
                text=item.text,
                image_path=item.image_path,
                lang=item.lang,
                label=0,
                original_event_id=item.event_id,
                image_event_id=item.event_id,
            )
        )

        candidates = [other for other in items if other.event_id != item.event_id]
        sampled = rng.sample(candidates, k=min(ooc_per_item, len(candidates)))
        for idx, mismatch in enumerate(sampled):
            pairs.append(
                SyntheticPair(
                    pair_id=f"{item.id}-ooc-{idx}",
                    text=item.text,
                    image_path=mismatch.image_path,
                    lang=item.lang,
                    label=1,
                    original_event_id=item.event_id,
                    image_event_id=mismatch.event_id,
                )
            )

    return pairs


def load_source_media_jsonl(path: Path) -> list[SourceMediaItem]:
    """Read SourceMediaItem records from a UTF-8 JSONL file."""
    items: list[SourceMediaItem] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                row = json.loads(stripped)
                items.append(SourceMediaItem(**row))
    return items


def main() -> None:
    """CLI entrypoint to generate synthetic out-of-context pairs JSONL."""
    parser = argparse.ArgumentParser(description="Generate synthetic OOC caption-image pairs")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    items = load_source_media_jsonl(args.input)
    pairs = generate_ooc_pairs(items, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        for pair in pairs:
            fh.write(pair.to_json() + "\n")
    print(f"Wrote {len(pairs)} pairs to {args.output}")


if __name__ == "__main__":
    main()
