"""FAISS index builder and search wrapper (with pure-NumPy fallback when faiss is absent)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from retrieval.build_corpus import CorpusDoc, load_corpus_jsonl, write_corpus_jsonl
from retrieval.embed import HashingDenseEmbedder, SentenceTransformerEmbedder, TextEmbedder


class VectorIndex:
    """Normalized inner-product vector index backed by FAISS or NumPy."""

    def __init__(
        self,
        embeddings: NDArray[np.float32],
        docs: list[CorpusDoc],
    ) -> None:
        if embeddings.shape[0] != len(docs):
            raise ValueError("embeddings rows must equal number of docs.")
        self.docs = docs
        self.embeddings = _l2_normalize(np.asarray(embeddings, dtype=np.float32))
        self.backend = "numpy"
        self._faiss_index: Any = None

        try:
            import faiss

            dim = int(self.embeddings.shape[1]) if self.embeddings.size else 1
            index = faiss.IndexFlatIP(dim)
            if self.embeddings.size:
                index.add(self.embeddings)
            self._faiss_index = index
            self.backend = "faiss"
        except ImportError:
            self._faiss_index = None

    def search(
        self, query_emb: NDArray[np.float32], top_k: int = 5
    ) -> list[tuple[CorpusDoc, float]]:
        """Return top_k (CorpusDoc, cosine_similarity) pairs sorted descending."""
        if not self.docs or top_k <= 0:
            return []
        q = _l2_normalize(np.asarray(query_emb, dtype=np.float32).reshape(1, -1))
        k = min(top_k, len(self.docs))

        if self._faiss_index is not None:
            scores, indices = self._faiss_index.search(q, k)
            return [
                (self.docs[int(idx)], float(score))
                for idx, score in zip(indices[0], scores[0], strict=True)
                if int(idx) >= 0
            ]

        sims = (self.embeddings @ q[0]).astype(np.float32)
        order = np.argsort(-sims)[:k]
        return [(self.docs[int(idx)], float(sims[int(idx)])) for idx in order]

    def save(self, index_dir: Path) -> Path:
        """Persist index vectors/FAISS file and doc metadata inside `index_dir`."""
        index_dir.mkdir(parents=True, exist_ok=True)
        write_corpus_jsonl(index_dir / "docs.jsonl", self.docs)
        np.savez_compressed(index_dir / "vectors.npz", embeddings=self.embeddings)
        meta = {"backend": self.backend, "count": len(self.docs)}
        if self._faiss_index is not None:
            import faiss

            faiss.write_index(self._faiss_index, str(index_dir / "corpus.faiss"))
        (index_dir / "index_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return index_dir

    @classmethod
    def load(cls, index_dir: Path) -> VectorIndex:
        """Load VectorIndex from `index_dir`."""
        docs = load_corpus_jsonl(index_dir / "docs.jsonl")
        with np.load(index_dir / "vectors.npz", allow_pickle=False) as data:
            embs = np.asarray(data["embeddings"], dtype=np.float32)
        return cls(embs, docs)


def _l2_normalize(arr: NDArray[np.float32]) -> NDArray[np.float32]:
    if arr.size == 0:
        return arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms == 0.0, 1.0, norms)
    return np.asarray(arr / safe_norms, dtype=np.float32)


def build_index_from_corpus(
    corpus_path: Path,
    index_dir: Path,
    embedder: TextEmbedder | None = None,
) -> VectorIndex:
    """Embed all documents in `corpus_path` and persist VectorIndex to `index_dir`."""
    docs = load_corpus_jsonl(corpus_path)
    active_embedder = embedder or HashingDenseEmbedder()
    embs = (
        active_embedder.encode([f"{d.title}. {d.text}" for d in docs])
        if docs
        else np.zeros((0, active_embedder.dim), dtype=np.float32)
    )
    index = VectorIndex(embs, docs)
    index.save(index_dir)
    return index


def main() -> None:
    """CLI entrypoint to build the retrieval index from corpus.jsonl."""
    parser = argparse.ArgumentParser(description="Build Pramaan FAISS/vector retrieval index")
    parser.add_argument("--corpus", type=Path, default=Path("retrieval/index/corpus.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("retrieval/index"))
    parser.add_argument(
        "--model",
        default="hashing",
        help="Embedder: 'hashing' (CPU smoke) or HF model name (e.g. sentence-transformers/LaBSE)",
    )
    args = parser.parse_args()

    embedder: TextEmbedder = (
        HashingDenseEmbedder()
        if args.model == "hashing"
        else SentenceTransformerEmbedder(args.model)
    )
    idx = build_index_from_corpus(args.corpus, args.out_dir, embedder=embedder)
    print(f"Built {idx.backend} index with {len(idx.docs)} docs in {args.out_dir}")


if __name__ == "__main__":
    main()
