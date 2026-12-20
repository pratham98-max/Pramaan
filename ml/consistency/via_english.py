"""Does the image-caption check work for Tamil and Bengali when the caption is put into English?

Multilingual CLIP cannot match Tamil or Bengali captions (ADR-0007). The app already asks Gemini for
the post's claim in English (ADR-0013), so the check compares that with the image (ADR-0015).
Tamil: FactDrill headlines. Bengali: English headlines machine-translated into Bengali first,
because there are no Bengali pairs, so that row is easier than real Bengali posts.

Run after `python -m ml.consistency.factdrill_pairs` (needs GEMINI_API_KEY the first time):
    python -m ml.consistency.via_english
Translations are kept in data/interim/via_english.json. Writes docs/results/clip_via_english.*.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

from apps.api.core.config import get_settings
from ml.consistency.factdrill_pairs import IMAGE_MODEL, OUT, TEXT_MODEL, _auc_interval

MODEL = "gemini-3.1-flash-lite"  # its own free allowance, so a test never uses up the app's
CACHE = Path("data/interim/via_english.json")
TO_ENGLISH = (
    "Translate the main factual claim of each social media post into English, as one short "
    "sentence of at most 12 words. Keep names, numbers and negations."
)
TO_BENGALI = "Translate each headline into natural Bengali."


def translate(texts: list[str], instruction: str, cache: dict[str, str]) -> list[str]:
    """Translate with Gemini, 20 texts a request, keeping every answer."""
    missing = [t for t in dict.fromkeys(texts) if f"{instruction}|{t}" not in cache]
    for i in range(0, len(missing), 20):
        part = missing[i : i + 20]
        prompt = (
            f'{instruction} Reply as a JSON object {{"t": [...]}} with exactly {len(part)} '
            f"strings in the same order.\n{json.dumps(part, ensure_ascii=False)}"
        )
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            },
            timeout=60,
        )
        resp.raise_for_status()
        answer = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])["t"]
        cache.update({f"{instruction}|{t}": str(a) for t, a in zip(part, answer, strict=True)})
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return [cache[f"{instruction}|{t}"] for t in texts]


def score(sims: list[float], labels: list[int], threshold: float) -> dict[str, Any]:
    """Ranking quality and the mistakes at the app's threshold (label 1 = wrong caption)."""
    from sklearn.metrics import roc_auc_score

    low = [s < threshold for s in sims]
    return {
        "pairs": len(labels),
        "roc_auc": round(float(roc_auc_score(labels, [-s for s in sims])), 3),
        "roc_auc_95ci": _auc_interval(sims, labels),
        "mismatches": sum(labels),
        "caught": sum(f and y == 1 for f, y in zip(low, labels, strict=True)),
        "matched": len(labels) - sum(labels),
        "wrongly_flagged": sum(f and y == 0 for f, y in zip(low, labels, strict=True)),
    }


def render(result: dict[str, Any]) -> str:
    """The Markdown table for docs/results/clip_via_english.md."""
    lines = [
        "# Image-caption match for Tamil and Bengali, through English",
        "",
        "FactDrill images with their own headline or another one, at the app's threshold "
        f"({result['threshold']}). Rebuild: `python -m ml.consistency.via_english`.",
        "",
        "| Captions | Pairs | ROC-AUC (95% CI) | Mismatches caught | Matched wrongly flagged |",
        "|---|---|---|---|---|",
    ]
    for name, r in result["rows"].items():
        low, high = r["roc_auc_95ci"]
        lines.append(
            f"| {name} | {r['pairs']} | {r['roc_auc']:.3f} ({low:.2f}-{high:.2f}) | "
            f"{r['caught']} of {r['mismatches']} | {r['wrongly_flagged']} of {r['matched']} |"
        )
    lines += [
        "",
        f"Translated with {MODEL}. The Bengali captions are English headlines translated into",
        "Bengali by the same model, so expect less on real Bengali posts.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Translate, score every variant and write the results."""
    import yaml
    from PIL import Image

    from ml.consistency.clip_score import SentenceTransformerMClipBackend

    config = yaml.safe_load(Path("config/thresholds.yaml").read_text(encoding="utf-8"))
    threshold = config["consistency"]["min_similarity"]
    get_settings()  # loads .env
    lines = (OUT / "pairs.jsonl").read_text(encoding="utf-8").splitlines()
    pairs = [json.loads(line) for line in lines]
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    tamil = [p for p in pairs if p["lang"] == "ta"]
    english = [p for p in pairs if p["lang"] == "en"]
    ta = [p["text"] for p in tamil]
    bn = translate([p["text"] for p in english], TO_BENGALI, cache)
    variants = {
        "Tamil, as written": (tamil, ta),
        "Tamil, through English": (tamil, translate(ta, TO_ENGLISH, cache)),
        "Bengali, as written": (english, bn),
        "Bengali, through English": (english, translate(bn, TO_ENGLISH, cache)),
    }
    model = SentenceTransformerMClipBackend(TEXT_MODEL, IMAGE_MODEL)
    rows = {}
    for name, (group, texts) in variants.items():
        images = [Image.open(p["image_path"]).convert("RGB") for p in group]
        sims = (model.encode_texts(texts) * model.encode_images(images)).sum(1)
        rows[name] = score([float(s) for s in sims], [p["label"] for p in group], threshold)
    result = {"threshold": threshold, "translated_with": MODEL, "rows": rows}
    out = Path("docs/results/clip_via_english")
    out.with_suffix(".json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    out.with_suffix(".md").write_text(render(result), encoding="utf-8")
    print(render(result))


if __name__ == "__main__":
    main()
