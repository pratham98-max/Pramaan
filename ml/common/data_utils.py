"""Dataset loading and tiny smoke-test sample preparation utilities."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scraper.schema import GoldItem, write_jsonl

SYNTHETIC_SMOKE_ITEMS: list[dict[str, object]] = [
    {
        "id": "sample-mr-01",
        "text": "पुणे शहरात जुना पूर व्हिडिओ आजचा म्हणून पसरवला जात आहे.",
        "lang": "mr",
        "label": "misleading",
        "source": "synthetic_smoke_fixture",
        "image_reused": True,
        "url": None,
    },
    {
        "id": "sample-mr-02",
        "text": "पुणे महानगरपालिकेने पाणीपुरवठा वेळापत्रक जाहीर केले आहे.",
        "lang": "mr",
        "label": "credible",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
    {
        "id": "sample-hi-01",
        "text": "वायरल संदेश में दावा किया गया है कि आज से सभी रेलगाड़ियां बंद हैं।",
        "lang": "hi",
        "label": "misleading",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
    {
        "id": "sample-hi-02",
        "text": "मौसम विभाग ने अगले दो दिनों के लिए सामान्य वर्षा का अनुमान जताया है।",
        "lang": "hi",
        "label": "credible",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
    {
        "id": "sample-ta-01",
        "text": "சென்னையில் பழைய மழைப் படம் இன்றைய செய்தியாகப் பகிரப்படுகிறது.",
        "lang": "ta",
        "label": "misleading",
        "source": "synthetic_smoke_fixture",
        "image_reused": True,
        "url": None,
    },
    {
        "id": "sample-ta-02",
        "text": "சென்னை மெட்ரோ ரயில் சேவைகள் இன்று வழக்கம்போல் இயங்குகின்றன.",
        "lang": "ta",
        "label": "credible",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
    {
        "id": "sample-bn-01",
        "text": "কলকাতায় পুরনো বন্যার ছবি আজকের ঘটনা বলে ছড়ানো হচ্ছে।",
        "lang": "bn",
        "label": "misleading",
        "source": "synthetic_smoke_fixture",
        "image_reused": True,
        "url": None,
    },
    {
        "id": "sample-bn-02",
        "text": "কলকাতা মেট্রো রেলের নতুন সময়সূচি আজ প্রকাশিত হয়েছে।",
        "lang": "bn",
        "label": "credible",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
    {
        "id": "sample-en-01",
        "text": "Viral post reuses 2019 archive flood photo claiming it occurred today.",
        "lang": "en",
        "label": "misleading",
        "source": "synthetic_smoke_fixture",
        "image_reused": True,
        "url": None,
    },
    {
        "id": "sample-en-02",
        "text": "Official civic bulletin confirms scheduled maintenance on Friday.",
        "lang": "en",
        "label": "credible",
        "source": "synthetic_smoke_fixture",
        "image_reused": False,
        "url": None,
    },
]


def prepare_sample_datasets(output_dir: Path = Path("data/samples")) -> Path:
    """Create tiny committed synthetic smoke-test fixtures under data/samples/.

    Args:
        output_dir: Destination directory for sample JSONL files.

    Returns:
        Path to the generated text_sample.jsonl file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    gold_items = [GoldItem.model_validate(row) for row in SYNTHETIC_SMOKE_ITEMS]
    gold_path = output_dir / "gold_sample.jsonl"
    write_jsonl(gold_path, gold_items)

    text_path = output_dir / "text_sample.jsonl"
    with text_path.open("w", encoding="utf-8") as fh:
        for item in gold_items:
            row = {
                "text": item.text,
                "lang": item.lang,
                "label": 1 if item.label == "misleading" else 0,
                "source": item.source,
            }
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return text_path


def main() -> None:
    """CLI entrypoint for dataset sample preparation."""
    parser = argparse.ArgumentParser(description="Prepare Pramaan smoke-test sample datasets")
    parser.add_argument("--prepare-samples", action="store_true", help="Write sample fixtures")
    parser.add_argument("--out-dir", type=Path, default=Path("data/samples"))
    args = parser.parse_args()

    if args.prepare_samples:
        path = prepare_sample_datasets(args.out_dir)
        print(f"Prepared sample fixtures at {path}")


if __name__ == "__main__":
    main()
