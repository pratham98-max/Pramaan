"""Frozen branch feature extraction and compressed disk caching for multimodal fusion."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from ml.consistency.clip_score import MClipScorer, SentenceTransformerMClipBackend

AblationMode = Literal[
    "text_only",
    "image_only",
    "text_image",
    "text_image_meta",
    "full_with_evidence",
]

ALL_ABLATION_MODES: tuple[AblationMode, ...] = (
    "text_only",
    "image_only",
    "text_image",
    "text_image_meta",
    "full_with_evidence",
)


@dataclass(frozen=True)
class FusionSample:
    """Multimodal training/evaluation sample (label: 0=credible, 1=misleading)."""

    id: str
    text: str
    image_path: Path | None
    lang: str
    label: int
    meta_feats: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])
    evidence_feats: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])


class FrozenEncoderBundle(Protocol):
    """Protocol for frozen branch encoders feeding the fusion layer."""

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        """Return [N, D_text] frozen CLS/pooled embeddings."""
        ...

    def encode_images(self, image_paths: list[Path | None]) -> NDArray[np.float32]:
        """Return [N, D_img] frozen image embeddings (zeros when image is absent)."""
        ...

    def compute_clip_sims(
        self,
        texts: list[str],
        image_paths: list[Path | None],
    ) -> NDArray[np.float32]:
        """Return [N, 1] mCLIP cosine similarities (0.0 when image is absent)."""
        ...


class HFFrozenEncoderBundle:
    """Frozen HuggingFace + mCLIP feature extractor (intended for Colab/GPU caching)."""

    def __init__(
        self,
        text_model_name: str = "xlm-roberta-base",
        image_model_name: str = "google/vit-base-patch16-224",
    ) -> None:
        import torch
        from transformers import AutoImageProcessor, AutoModel, AutoTokenizer

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self._tokenizer = AutoTokenizer.from_pretrained(text_model_name)
        self._text_model = AutoModel.from_pretrained(text_model_name).to(self.device).eval()
        self._img_proc = AutoImageProcessor.from_pretrained(image_model_name)
        self._img_model = AutoModel.from_pretrained(image_model_name).to(self.device).eval()
        self._clip = MClipScorer(SentenceTransformerMClipBackend())

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        """Extract frozen mean-pooled text embeddings."""
        import torch

        encoded = self._tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=256,
            return_tensors="pt",
        ).to(self.device)
        with torch.no_grad():
            out = self._text_model(**encoded)
            cls_vecs = out.last_hidden_state[:, 0, :].detach().cpu().numpy()
        return np.asarray(cls_vecs, dtype=np.float32)

    def encode_images(self, image_paths: list[Path | None]) -> NDArray[np.float32]:
        """Extract frozen ViT CLS embeddings (zeros for missing images)."""
        import torch

        hidden_dim = int(self._img_model.config.hidden_size)
        out_vecs = np.zeros((len(image_paths), hidden_dim), dtype=np.float32)
        valid_pairs = [(i, p) for i, p in enumerate(image_paths) if p is not None and p.exists()]
        if not valid_pairs:
            return out_vecs

        imgs = [Image.open(p).convert("RGB") for _, p in valid_pairs]
        try:
            inputs = self._img_proc(imgs, return_tensors="pt").to(self.device)
            with torch.no_grad():
                outputs = self._img_model(**inputs)
                vecs = outputs.last_hidden_state[:, 0, :].detach().cpu().numpy()
            for row_idx, (sample_idx, _) in enumerate(valid_pairs):
                out_vecs[sample_idx] = vecs[row_idx]
        finally:
            for img in imgs:
                img.close()
        return out_vecs

    def compute_clip_sims(
        self,
        texts: list[str],
        image_paths: list[Path | None],
    ) -> NDArray[np.float32]:
        """Compute mCLIP cosine similarity per pair."""
        sims = np.zeros((len(texts), 1), dtype=np.float32)
        for idx, (text, img_path) in enumerate(zip(texts, image_paths, strict=True)):
            if img_path is not None and img_path.exists():
                scored = self._clip.score_pair(text, img_path.read_bytes())
                sims[idx, 0] = float(scored["cosine_similarity"])
        return sims


@dataclass
class FeatureBundle:
    """Cached branch feature matrices aligned by sample index."""

    ids: list[str]
    langs: list[str]
    labels: NDArray[np.int64]
    text_emb: NDArray[np.float32]
    image_emb: NDArray[np.float32]
    clip_sim: NDArray[np.float32]
    meta_feats: NDArray[np.float32]
    evidence_feats: NDArray[np.float32]

    def save(self, cache_path: Path) -> Path:
        """Persist arrays to `.npz` and string metadata to sibling `.meta.json`."""
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            cache_path,
            labels=self.labels,
            text_emb=self.text_emb,
            image_emb=self.image_emb,
            clip_sim=self.clip_sim,
            meta_feats=self.meta_feats,
            evidence_feats=self.evidence_feats,
        )
        meta_path = cache_path.with_suffix(".meta.json")
        meta_path.write_text(
            json.dumps({"ids": self.ids, "langs": self.langs}, indent=2),
            encoding="utf-8",
        )
        return cache_path

    @classmethod
    def load(cls, cache_path: Path) -> FeatureBundle:
        """Load cached FeatureBundle without pickle."""
        meta = json.loads(cache_path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        with np.load(cache_path, allow_pickle=False) as data:
            return cls(
                ids=[str(x) for x in meta["ids"]],
                langs=[str(x) for x in meta["langs"]],
                labels=np.asarray(data["labels"], dtype=np.int64),
                text_emb=np.asarray(data["text_emb"], dtype=np.float32),
                image_emb=np.asarray(data["image_emb"], dtype=np.float32),
                clip_sim=np.asarray(data["clip_sim"], dtype=np.float32),
                meta_feats=np.asarray(data["meta_feats"], dtype=np.float32),
                evidence_feats=np.asarray(data["evidence_feats"], dtype=np.float32),
            )


def build_and_cache_features(
    samples: list[FusionSample],
    encoder: FrozenEncoderBundle,
    cache_path: Path | None = None,
) -> FeatureBundle:
    """Extract branch embeddings and tabular signals, optionally caching to disk."""
    if not samples:
        raise ValueError("samples must not be empty.")
    texts = [s.text for s in samples]
    image_paths = [s.image_path for s in samples]

    bundle = FeatureBundle(
        ids=[s.id for s in samples],
        langs=[s.lang for s in samples],
        labels=np.asarray([s.label for s in samples], dtype=np.int64),
        text_emb=encoder.encode_texts(texts),
        image_emb=encoder.encode_images(image_paths),
        clip_sim=encoder.compute_clip_sims(texts, image_paths),
        meta_feats=np.asarray([s.meta_feats for s in samples], dtype=np.float32),
        evidence_feats=np.asarray([s.evidence_feats for s in samples], dtype=np.float32),
    )
    if cache_path is not None:
        bundle.save(cache_path)
    return bundle


def slice_ablation_features(bundle: FeatureBundle, mode: AblationMode) -> NDArray[np.float32]:
    """Concatenate modality feature blocks according to the requested ablation mode."""
    if mode == "text_only":
        return bundle.text_emb
    if mode == "image_only":
        return bundle.image_emb
    if mode == "text_image":
        return np.concatenate([bundle.text_emb, bundle.image_emb, bundle.clip_sim], axis=1)
    if mode == "text_image_meta":
        return np.concatenate(
            [bundle.text_emb, bundle.image_emb, bundle.clip_sim, bundle.meta_feats],
            axis=1,
        )
    if mode == "full_with_evidence":
        return np.concatenate(
            [
                bundle.text_emb,
                bundle.image_emb,
                bundle.clip_sim,
                bundle.meta_feats,
                bundle.evidence_feats,
            ],
            axis=1,
        )
    raise ValueError(f"Unsupported ablation mode: {mode}")
