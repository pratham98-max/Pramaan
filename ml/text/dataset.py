"""Unified multilingual text dataset loaders and label mapping for ml/text/."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BinaryLabel = Literal[0, 1]

# Documented label mapping across datasets: 0 = credible/real, 1 = misleading/fake
# Items mapped to None (e.g., unverifiable) are excluded from binary training splits.
LABEL_MAPS: dict[str, dict[str, int | None]] = {
    "hinfakenews": {
        "fake": 1,
        "false": 1,
        "misleading": 1,
        "1": 1,
        "real": 0,
        "true": 0,
        "credible": 0,
        "0": 0,
    },
    "ieee_indic": {
        "fake": 1,
        "misleading": 1,
        "1": 1,
        "real": 0,
        "credible": 0,
        "0": 0,
    },
    "xfact": {
        "false": 1,
        "mostly-false": 1,
        "pants-on-fire": 1,
        "half-true": 1,
        "partly-false": 1,
        "true": 0,
        "mostly-true": 0,
        "unverifiable": None,
        "other": None,
        "complicated/hard to categorize": None,
    },
    "pramaan_gold": {
        "misleading": 1,
        "1": 1,
        "credible": 0,
        "0": 0,
        "unverifiable": None,
    },
}


@dataclass(frozen=True)
class TextRecord:
    """Unified text classification record (schema: text, lang, label, source)."""

    text: str
    lang: str
    label: int
    source: str


def map_label(dataset_name: str, raw_label: object) -> int | None:
    """Map a dataset-specific label onto {0=credible, 1=misleading} or None to skip."""
    key = str(raw_label).strip().lower()
    mapping = LABEL_MAPS.get(dataset_name, LABEL_MAPS["pramaan_gold"])
    if key in mapping:
        return mapping[key]
    return None


def _iter_rows(path: Path) -> list[dict[str, object]]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        rows: list[dict[str, object]] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    obj = json.loads(stripped)
                    if isinstance(obj, dict):
                        rows.append(obj)
        return rows
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        with path.open("r", encoding="utf-8", newline="") as fh:
            return [dict(row) for row in csv.DictReader(fh, delimiter=delimiter)]
    raise ValueError(f"Unsupported dataset format: {path}")


def _load_mapped_dataset(
    path: Path,
    dataset_name: str,
    text_keys: tuple[str, ...],
    label_keys: tuple[str, ...],
    lang_keys: tuple[str, ...],
    default_lang: str,
) -> list[TextRecord]:
    records: list[TextRecord] = []
    for row in _iter_rows(path):
        text = next((str(row[k]).strip() for k in text_keys if row.get(k)), "")
        raw_label = next((row[k] for k in label_keys if row.get(k) is not None), None)
        if not text or raw_label is None:
            continue
        mapped = map_label(dataset_name, raw_label)
        if mapped is None:
            continue
        lang = next(
            (str(row[k]).strip().lower() for k in lang_keys if row.get(k)),
            default_lang,
        )
        source = str(row.get("source") or dataset_name).strip()
        records.append(TextRecord(text=text[:5000], lang=lang, label=mapped, source=source))
    return records


def load_hinfakenews(path: Path) -> list[TextRecord]:
    """Load HinFakeNews CSV/JSONL records into unified TextRecord list."""
    return _load_mapped_dataset(
        path=path,
        dataset_name="hinfakenews",
        text_keys=("text", "news", "headline", "title"),
        label_keys=("label", "target", "verdict"),
        lang_keys=("lang", "language"),
        default_lang="hi",
    )


def load_ieee_indic(path: Path) -> list[TextRecord]:
    """Load Combined Indic Dataset (IEEE DataPort) into unified TextRecord list."""
    return _load_mapped_dataset(
        path=path,
        dataset_name="ieee_indic",
        text_keys=("text", "statement", "post", "headline"),
        label_keys=("label", "class", "verdict"),
        lang_keys=("lang", "language"),
        default_lang="hi",
    )


def load_xfact(path: Path) -> list[TextRecord]:
    """Load X-Fact TSV/CSV/JSONL records into unified TextRecord list."""
    return _load_mapped_dataset(
        path=path,
        dataset_name="xfact",
        text_keys=("claim", "text", "sentence"),
        label_keys=("label", "veracity", "rating"),
        lang_keys=("language", "lang"),
        default_lang="en",
    )


def load_pramaan_jsonl(path: Path) -> list[TextRecord]:
    """Load Pramaan gold/sample JSONL records into unified TextRecord list."""
    return _load_mapped_dataset(
        path=path,
        dataset_name="pramaan_gold",
        text_keys=("text",),
        label_keys=("label",),
        lang_keys=("lang",),
        default_lang="mr",
    )


LOADERS = {
    "hinfakenews": load_hinfakenews,
    "ieee_indic": load_ieee_indic,
    "xfact": load_xfact,
    "pramaan_gold": load_pramaan_jsonl,
}


def load_unified_datasets(sources: list[tuple[str, Path]]) -> list[TextRecord]:
    """Load and concatenate multiple named dataset files into a unified list."""
    combined: list[TextRecord] = []
    for name, path in sources:
        loader = LOADERS.get(name)
        if loader is None:
            raise ValueError(f"Unknown dataset loader: {name}")
        combined.extend(loader(path))
    return combined


def compute_class_weights(records: list[TextRecord]) -> tuple[float, float]:
    """Compute balanced inverse-frequency class weights (w0, w1) for labels {0, 1}."""
    if not records:
        return (1.0, 1.0)
    n_total = len(records)
    c0 = sum(1 for r in records if r.label == 0)
    c1 = sum(1 for r in records if r.label == 1)
    w0 = n_total / (2.0 * max(1, c0))
    w1 = n_total / (2.0 * max(1, c1))
    return (round(w0, 4), round(w1, 4))
