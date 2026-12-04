"""Evaluate retrieval Recall@k on held-out fact-checked claim queries."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from retrieval.build_index import VectorIndex
from retrieval.embed import HashingDenseEmbedder, SentenceTransformerEmbedder, TextEmbedder


@dataclass(frozen=True)
class RetrievalQuery:
    """Query claim paired with ground-truth relevant document IDs."""

    query_id: str
    claim: str
    relevant_doc_ids: set[str]
    lang: str = "en"


def compute_recall_at_k(
    retrieved_ids_per_query: list[list[str]],
    relevant_sets: list[set[str]],
    ks: tuple[int, ...] = (1, 3, 5),
) -> dict[str, float]:
    """Compute Recall@k (fraction of queries with >=1 relevant doc in top-k)."""
    if not retrieved_ids_per_query or len(retrieved_ids_per_query) != len(relevant_sets):
        raise ValueError("retrieved_ids_per_query and relevant_sets must be non-empty and equal.")

    n = len(relevant_sets)
    metrics: dict[str, float] = {}
    for k in ks:
        hits = sum(
            1
            for retrieved, rel in zip(retrieved_ids_per_query, relevant_sets, strict=True)
            if set(retrieved[:k]) & rel
        )
        metrics[f"recall@{k}"] = round(hits / n, 4)
    return metrics


def evaluate_retrieval(
    queries: list[RetrievalQuery],
    index: VectorIndex,
    embedder: TextEmbedder,
    ks: tuple[int, ...] = (1, 3, 5),
) -> dict[str, Any]:
    """Run vector search for all queries and compute overall Recall@k."""
    max_k = max(ks)
    query_embs = embedder.encode([q.claim for q in queries])
    retrieved_lists: list[list[str]] = []
    for i in range(len(queries)):
        hits = index.search(query_embs[i], top_k=max_k)
        retrieved_lists.append([doc.doc_id for doc, _ in hits])

    recalls = compute_recall_at_k(
        retrieved_lists,
        [q.relevant_doc_ids for q in queries],
        ks=ks,
    )
    return {"support": len(queries), "backend": index.backend, **recalls}


def main() -> None:
    """CLI entrypoint for retrieval evaluation."""
    parser = argparse.ArgumentParser(description="Evaluate Pramaan retrieval Recall@k")
    parser.add_argument("--index-dir", type=Path, default=Path("retrieval/index"))
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("docs/results/retrieval_eval.json"))
    parser.add_argument("--model", default="hashing")
    args = parser.parse_args()

    raw_rows = [
        json.loads(line)
        for line in args.queries.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    queries = [
        RetrievalQuery(
            query_id=str(r["query_id"]),
            claim=str(r["claim"]),
            relevant_doc_ids={str(x) for x in r["relevant_doc_ids"]},
            lang=str(r.get("lang", "en")),
        )
        for r in raw_rows
    ]
    index = VectorIndex.load(args.index_dir)
    embedder: TextEmbedder = (
        HashingDenseEmbedder()
        if args.model == "hashing"
        else SentenceTransformerEmbedder(args.model)
    )
    res = evaluate_retrieval(queries, index, embedder)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
