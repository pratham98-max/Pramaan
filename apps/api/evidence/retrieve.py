"""Local corpus evidence retrieval over FAISS / VectorIndex."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from retrieval.build_index import VectorIndex
from retrieval.embed import TextEmbedder

# Google's file always has a nearest fact-check. On 37 posts in five languages (2026-12-25) the best
# match of a real rumour scored 0.870 or more, and everyday posts matched unrelated ones at 0.80 to
# 0.87: this drops most of those, not all. Only for multilingual-e5-base, which built the file.
FEED_MIN_SIMILARITY = 0.85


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
    link_blocked: bool = False  # its page answered 403: shown only if its rating is used (ADR-0004)
    english_claim: str = ""  # the translated post claim that found it (ADR-0013)
    # From Google's file, or found by the picture: counts only if the AI confirms it (ADR-0014).
    by_meaning: bool = False


class LocalCorpusRetriever:
    """Retrieves top-k evidence candidates from a loaded VectorIndex."""

    def __init__(
        self,
        index: VectorIndex,
        embedder: TextEmbedder,
        min_similarity: float = 0.50,
        by_meaning: bool = False,
    ) -> None:
        """`min_similarity` is the cut-off for corpus hits; it depends on the embedder.

        `by_meaning` marks Google's fact-check file, whose rows are fact-checks, not corpus hits.
        """
        self._index = index
        self._by_meaning = by_meaning
        self._embedder = embedder
        self.min_similarity = min_similarity

    @property
    def version(self) -> str:
        """Embedder name reported in the API's model_versions."""
        name = Path(self._embedder.model_name).name
        return "hashing-char-ngram" if name == "hashing" else name

    def same_model(self, index: VectorIndex) -> LocalCorpusRetriever:
        """A search of Google's fact-check file that shares this retriever's loaded model."""
        return LocalCorpusRetriever(index, self._embedder, self.min_similarity, by_meaning=True)

    def retrieve(self, query: str, top_k: int = 5) -> list[EvidenceCandidate]:
        """Search the local vector index for `query` and return EvidenceCandidates."""
        if not query.strip() or top_k <= 0 or not self._index.docs:
            return []
        q_emb = self._embedder.encode_queries([query])[0]
        hits = self._index.search(q_emb, top_k=top_k)
        candidates: list[EvidenceCandidate] = []
        for doc, sim in hits:
            if self._by_meaning and sim < FEED_MIN_SIMILARITY:
                continue
            candidates.append(
                EvidenceCandidate(
                    doc_id=doc.doc_id,
                    title=doc.title,
                    url=doc.url,
                    publisher=doc.source,
                    date=doc.published_at[:10],
                    snippet=doc.text[:400],
                    similarity=round(max(0.0, min(1.0, float(sim))), 4),
                    source_type="factcheck_api" if self._by_meaning else "corpus",
                    verdict_hint=doc.label,
                    by_meaning=self._by_meaning,
                )
            )
        return candidates
