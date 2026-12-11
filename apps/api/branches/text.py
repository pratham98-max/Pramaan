"""Text misinformation branch implementing the Branch protocol."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.api.branches.base import BranchResult
from ml.text.baseline import TfidfLogisticBaseline
from ml.text.dataset import TextRecord, load_pramaan_jsonl


def _try_load_hf_text_model(model_dir: Path) -> tuple[Any, Any, Any] | None:
    if not (model_dir / "config.json").exists():
        return None
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        model = AutoModelForSequenceClassification.from_pretrained(str(model_dir))
        model.eval()
        return tokenizer, model, torch
    except Exception:
        return None


class TextBranch:
    """Multilingual text credibility branch backed by HF checkpoint or TF-IDF+LR baseline."""

    def __init__(
        self,
        training_paths: list[Path] | None = None,
        model_dir: Path = Path("models/text_multi_xlmr"),
    ) -> None:
        self._hf_bundle = _try_load_hf_text_model(model_dir)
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
            encoded = tokenizer(text, return_tensors="pt", truncation=True, max_length=256)
            with torch.no_grad():
                logits = model(**encoded).logits[0]
                probs = torch.softmax(logits, dim=-1).tolist()
            return max(0.0, min(1.0, float(probs[0])))
        probs = self._baseline.pipeline.predict_proba([text])[0]
        # Class 0 = credible, Class 1 = misleading
        return max(0.0, min(1.0, float(probs[0])))

    def predict(self, inputs: dict[str, Any]) -> BranchResult:
        """Evaluate post text and return BranchResult with credibility confidence."""
        text = str(inputs.get("text", "")).strip()
        if not text:
            return BranchResult(score=0.5, status="unavailable", summary="Empty text input")

        p_credible = self.predict_credible_prob(text)
        summary = (
            "Credible factual phrasing"
            if p_credible >= 0.65
            else (
                "High misinformation phrasing"
                if p_credible <= 0.40
                else "Mixed or uncertain text cues"
            )
        )
        return BranchResult(
            score=round(p_credible, 4),
            status="ok",
            summary=summary,
            features={"p_credible": p_credible, "predict_credible_fn": self.predict_credible_prob},
        )
