"""Text misinformation branch implementing the Branch protocol."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from apps.api.branches.base import BranchResult
from ml.text.baseline import TfidfLogisticBaseline
from ml.text.dataset import TextRecord, load_pramaan_jsonl

logger = logging.getLogger(__name__)


def _try_load_hf_text_model(model_dir: Path) -> tuple[Any, Any, Any] | None:
    if not (model_dir / "config.json").exists():
        return None
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        model = AutoModelForSequenceClassification.from_pretrained(str(model_dir))
        model.to("cuda" if torch.cuda.is_available() else "cpu").eval()
        return tokenizer, model, torch
    except Exception as exc:  # start with the fallback rather than not at all
        logger.warning("style model not loaded from %s: %s", model_dir, exc)
        return None


def _load_temperature(model_dir: Path) -> float:
    """Calibration temperature fitted at training time; 1.0 (no change) if there is none."""
    path = model_dir / "calibration.json"
    if not path.exists():
        return 1.0
    return float(json.loads(path.read_text(encoding="utf-8"))["temperature"])


class TextBranch:
    """Writing-style signal from a HF checkpoint or a TF-IDF+LR fallback.

    Experimental: fusion gives it no weight (docs/results/text_style_comparison.md).
    """

    def __init__(
        self,
        training_paths: list[Path] | None = None,
        model_dir: Path = Path("models/style_xlmr"),
    ) -> None:
        self._hf_bundle = _try_load_hf_text_model(model_dir)
        self.model_name = model_dir.name if self._hf_bundle else "tfidf-lr (smoke data only)"
        self.temperature = _load_temperature(model_dir) if self._hf_bundle else 1.0
        self._baseline = TfidfLogisticBaseline(seed=42)
        records: list[TextRecord] = []
        paths = training_paths or [
            Path("tests/fixtures/text_50_sample.jsonl"),
            Path("data/samples/text_sample.jsonl"),
        ]
        for path in paths:
            if path.exists():
                records.extend(load_pramaan_jsonl(path))

        if not records:
            records = [
                TextRecord("Official press release confirmed schedule", "en", 0, "seed"),
                TextRecord("Fake viral rumor shared without proof", "en", 1, "seed"),
            ]
        self._baseline.fit(records)

    def predict_credible_prob(self, text: str) -> float:
        """Return probability [0, 1] that `text` is credible (0=misleading, 1=credible)."""
        if not text.strip():
            return 0.5
        if self._hf_bundle is not None:
            tokenizer, model, torch = self._hf_bundle
            encoded = tokenizer(text, return_tensors="pt", truncation=True, max_length=128)
            with torch.no_grad():
                device_inputs = {
                    k: v.to(getattr(model, "device", "cpu")) for k, v in encoded.items()
                }
                logits = model(**device_inputs).logits[0]
                probs = torch.softmax(logits / self.temperature, dim=-1).tolist()
            return max(0.0, min(1.0, float(probs[0])))
        probs = self._baseline.pipeline.predict_proba([text])[0]
        # Class 0 = credible, Class 1 = misleading
        return max(0.0, min(1.0, float(probs[0])))

    def predict(self, inputs: dict[str, Any]) -> BranchResult:
        """Evaluate post text and return BranchResult with credibility confidence."""
        text = str(inputs.get("text", "")).strip()
        if not text:
            return BranchResult(score=0.5, status="skipped", summary="No text to check")

        p_credible = self.predict_credible_prob(text)
        resembles = (
            "credible claims"
            if p_credible >= 0.65
            else "misleading claims" if p_credible <= 0.40 else "neither class clearly"
        )
        summary = f"Experimental, not part of the score: writing style resembles {resembles}"
        return BranchResult(
            score=round(p_credible, 4),
            status="ok",
            summary=summary,
            features={"p_credible": p_credible, "predict_credible_fn": self.predict_credible_prob},
        )
