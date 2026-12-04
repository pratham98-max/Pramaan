"""Local corpus evidence retrieval over FAISS / VectorIndex."""

from __future__ import annotations

from dataclasses import dataclass

from retrieval.build_index import VectorIndex
from retrieval.embed import TextEmbedder


@dataclass(frozen=True)
class EvidenceCandidate:
    """Retrieved evidence document prior to stance scoring and link validation."""

    doc_id: str
    title: str
    url: str
    publisher: str
    date: str
    snippet: str
    similarity: float
    source_type: str = "corpus"
    verdict_hint: str | None = None


class LocalCorpusRetriever:
    """Retrieves top-k evidence candidates from a loaded VectorIndex."""

    def __init__(self, index: VectorIndex, embedder: TextEmbedder) -> None:
        self._index = index
        self._embedder = embedder

    def retrieve(self, query: str, top_k: int = 5) -> list[EvidenceCandidate]:
        """Search the local vector index for `query` and return EvidenceCandidates."""
        if not query.strip() or top_k <= 0 or not self._index.docs:
            return []
        q_emb = self._embedder.encode([query])[0]
        hits = self._index.search(q_emb, top_k=top_k)
        candidates: list[EvidenceCandidate] = []
        for doc, sim in hits:
            candidates.append(
                EvidenceCandidate(
                    doc_id=doc.doc_id,
                    title=doc.title,
                    url=doc.url,
                    publisher=doc.source,
                    date=doc.published_at[:10],
                    snippet=doc.text[:400],
                    similarity=round(max(0.0, min(1.0, float(sim))), 4),
                    source_type="corpus",
                    verdict_hint=doc.label,
                )
            )
        return candidates
