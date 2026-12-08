"""Build a deduplicated multilingual retrieval corpus JSONL from fact-checks and news."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class CorpusDoc:
    """Single searchable document in the Pramaan evidence corpus."""

    doc_id: str
    source: str
    url: str
    lang: str
    title: str
    text: str
    published_at: str
    label: str | None = None

    def to_json(self) -> str:
        """Serialize document to a JSON line."""
        return json.dumps(asdict(self), ensure_ascii=False)


def _make_doc_id(url: str, text: str) -> str:
    digest = hashlib.sha256(f"{url}|{text}".encode()).hexdigest()
    return f"doc-{digest[:16]}"


def _is_domain_allowed(url: str, allowlist: set[str] | None) -> bool:
    if not allowlist:
        return True
    host = (urlparse(url).hostname or "").lower()
    return any(host == dom or host.endswith(f".{dom}") for dom in allowlist)


def load_corpus_jsonl(path: Path) -> list[CorpusDoc]:
    """Load CorpusDoc records from a UTF-8 JSONL file."""
    docs: list[CorpusDoc] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                row = json.loads(stripped)
                docs.append(CorpusDoc(**row))
    return docs


def write_corpus_jsonl(path: Path, docs: list[CorpusDoc]) -> int:
    """Write CorpusDoc records to a UTF-8 JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for doc in docs:
            fh.write(doc.to_json() + "\n")
    return len(docs)


def build_corpus_from_jsonl(
    input_paths: list[Path],
    allowlist_domains: set[str] | None = None,
) -> list[CorpusDoc]:
    """Read raw/gold/factcheck JSONL inputs, deduplicate by URL, and normalize to CorpusDoc."""
    seen_urls: set[str] = set()
    docs: list[CorpusDoc] = []

    for path in input_paths:
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                row = json.loads(stripped)
                url = str(row.get("url") or "").strip()
                text = str(row.get("text") or "").strip()
                if not url or not text or url in seen_urls:
                    continue
                if not _is_domain_allowed(url, allowlist_domains):
                    continue
                seen_urls.add(url)
                title = str(row.get("title") or text[:120]).strip()
                docs.append(
                    CorpusDoc(
                        doc_id=str(row.get("doc_id") or _make_doc_id(url, text)),
                        source=str(row.get("source") or row.get("platform") or "corpus").strip(),
                        url=url,
                        lang=str(row.get("lang") or "en").strip(),
                        title=title,
                        text=text[:5000],
                        published_at=str(
                            row.get("published_at") or row.get("timestamp") or "1970-01-01"
                        ).strip(),
                        label=str(row["label"]) if row.get("label") is not None else None,
                    )
                )
    return docs


def main() -> None:
    """CLI entrypoint to build retrieval/index/corpus.jsonl."""
    parser = argparse.ArgumentParser(description="Build Pramaan retrieval corpus JSONL")
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("retrieval/index/corpus.jsonl"))
    args = parser.parse_args()

    docs = build_corpus_from_jsonl(args.inputs)
    count = write_corpus_jsonl(args.out, docs)
    print(f"Wrote {count} corpus documents to {args.out}")


if __name__ == "__main__":
    main()
