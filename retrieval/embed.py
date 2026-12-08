"""Multilingual text embedding wrappers for retrieval indexing and search."""

from __future__ import annotations

import hashlib
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray


class TextEmbedder(Protocol):
    """Protocol for dense L2-normalized text embedders."""

    @property
    def dim(self) -> int:
        """Embedding vector dimensionality."""
        ...

    def encode(self, texts: list[str]) -> NDArray[np.float32]:
        """Encode texts into L2-normalized float32 embeddings [N, dim]."""
        ...


class SentenceTransformerEmbedder:
    """Wrapper around LaBSE or multilingual-e5-base via sentence-transformers."""

    def __init__(self, model_name: str = "sentence-transformers/LaBSE") -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model: Any = SentenceTransformer(model_name)
        self._dim = int(self._model.get_sentence_embedding_dimension())

    @property
    def dim(self) -> int:
        return self._dim

    def encode(self, texts: list[str]) -> NDArray[np.float32]:
        """Encode strings using sentence-transformers with L2 normalization."""
        if "e5" in self.model_name.lower():
            texts = [
                f"passage: {t}" if not t.startswith(("query:", "passage:")) else t for t in texts
            ]
        embs = self._model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(embs, dtype=np.float32)


class HashingDenseEmbedder:
    """Lightweight deterministic char-ngram dense embedder for offline tests and CPU fallback."""

    def __init__(self, dim: int = 384) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def encode(self, texts: list[str]) -> NDArray[np.float32]:
        """Project texts into L2-normalized character 3-5 gram vectors."""
        mat = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            cleaned = " ".join(text.lower().split())
            tokens = cleaned.split()
            features: list[str] = list(tokens)
            for n in (3, 4, 5):
                if len(cleaned) >= n:
                    features.extend(cleaned[i : i + n] for i in range(len(cleaned) - n + 1))
            for feat in features:
                digest = hashlib.blake2b(feat.encode(), digest_size=4).digest()
                bucket = int.from_bytes(digest, "big") % self._dim
                mat[row_idx, bucket] += 1.0
            norm = float(np.linalg.norm(mat[row_idx]))
            if norm > 0.0:
                mat[row_idx] /= norm
        return mat
