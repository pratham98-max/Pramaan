"""Multilingual CLIP (mCLIP) image-text consistency scorer."""

from __future__ import annotations

from io import BytesIO
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from ml.image.ela import upright_rgb


class ClipEmbedderBackend(Protocol):
    """Protocol for text and image embedding backends."""

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        """Encode a batch of multilingual captions into float32 embeddings."""
        ...

    def encode_images(self, images: list[Image.Image]) -> NDArray[np.float32]:
        """Encode a batch of PIL RGB images into float32 embeddings."""
        ...


class SentenceTransformerMClipBackend:
    """Wrapper around sentence-transformers multilingual CLIP models."""

    def __init__(
        self,
        text_model_name: str = "sentence-transformers/clip-ViT-B-32-multilingual-v1",
        image_model_name: str = "clip-ViT-B-32",
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self._text_model: Any = SentenceTransformer(text_model_name)
        self._image_model: Any = SentenceTransformer(image_model_name)

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        """Encode text strings using multilingual CLIP text tower."""
        embs = self._text_model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(embs, dtype=np.float32)

    def encode_images(self, images: list[Image.Image]) -> NDArray[np.float32]:
        """Encode RGB PIL images using aligned CLIP vision tower."""
        embs = self._image_model.encode(images, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(embs, dtype=np.float32)


def cosine_similarity(vec_a: NDArray[np.float32], vec_b: NDArray[np.float32]) -> float:
    """Compute L2-normalized cosine similarity in [-1.0, 1.0]."""
    norm_a = float(np.linalg.norm(vec_a))
    norm_b = float(np.linalg.norm(vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = float(np.dot(vec_a, vec_b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, sim))


class MClipScorer:
    """Computes caption-image cosine similarity and normalized consistency confidence."""

    def __init__(self, backend: ClipEmbedderBackend) -> None:
        self._backend = backend

    def score_pair(self, text: str, image_bytes: bytes) -> dict[str, float]:
        """Return raw cosine similarity and [0, 1] consistency score."""
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = upright_rgb(img)
            txt_emb = self._backend.encode_texts([text])[0]
            img_emb = self._backend.encode_images([rgb])[0]
        sim = cosine_similarity(txt_emb, img_emb)
        # Typical CLIP similarities sit around [0.10, 0.40]; map [-1, 1] -> [0, 1] smoothly.
        normalized = max(0.0, min(1.0, (sim + 0.1) / 0.5))
        return {
            "cosine_similarity": round(sim, 4),
            "consistency_score": round(normalized, 4),
        }

    def score_batch(self, texts: list[str], images: list[Image.Image]) -> list[float]:
        """Score a parallel list of captions and PIL images returning cosine similarities."""
        if len(texts) != len(images):
            raise ValueError("texts and images must have identical lengths.")
        if not texts:
            return []
        txt_embs = self._backend.encode_texts(texts)
        img_embs = self._backend.encode_images(images)
        return [
            round(
                cosine_similarity(
                    np.asarray(txt_embs[idx], dtype=np.float32),
                    np.asarray(img_embs[idx], dtype=np.float32),
                ),
                4,
            )
            for idx in range(len(texts))
        ]
