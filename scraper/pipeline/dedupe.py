"""MinHash / shingle deduplication for scraped social-media and fact-check posts."""

from __future__ import annotations

import hashlib
import re

from scraper.schema import RawPost

_NON_WORD_RE = re.compile(r"\s+")
_PRIME = (1 << 61) - 1


def normalize_for_dedupe(text: str) -> str:
    """Lowercase and collapse whitespace for shingle comparison."""
    return _NON_WORD_RE.sub(" ", text.strip().lower())


def char_shingles(text: str, k: int = 5) -> set[str]:
    """Return character k-shingles for near-duplicate matching."""
    cleaned = normalize_for_dedupe(text)
    if len(cleaned) <= k:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + k] for i in range(len(cleaned) - k + 1)}


def minhash_signature(shingles: set[str], num_perm: int = 64) -> tuple[int, ...]:
    """Compute a deterministic MinHash signature over character shingles.

    Args:
        shingles: Set of character k-shingles.
        num_perm: Number of hash permutations in the signature.

    Returns:
        Tuple of minimum hashed values per permutation.
    """
    if not shingles:
        return (0,) * num_perm

    sig: list[int] = []
    for seed in range(num_perm):
        min_val = _PRIME
        for shingle in shingles:
            digest = hashlib.blake2b(f"{seed}:{shingle}".encode(), digest_size=8).digest()
            val = int.from_bytes(digest, "big") % _PRIME
            if val < min_val:
                min_val = val
        sig.append(min_val)
    return tuple(sig)


def signature_similarity(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    """Estimate Jaccard similarity from two equal-length MinHash signatures."""
    if not sig_a or len(sig_a) != len(sig_b):
        return 0.0
    matches = sum(1 for a, b in zip(sig_a, sig_b, strict=True) if a == b)
    return matches / len(sig_a)


def dedupe_posts(
    posts: list[RawPost],
    similarity_threshold: float = 0.85,
    num_perm: int = 64,
) -> list[RawPost]:
    """Remove exact URL duplicates and near-duplicate texts using MinHash signatures.

    Args:
        posts: RawPost records in ingestion order.
        similarity_threshold: Minimum estimated Jaccard similarity to treat as duplicate.
        num_perm: MinHash signature length.

    Returns:
        Deduplicated list of RawPost items preserving first occurrence.
    """
    seen_urls: set[str] = set()
    kept: list[RawPost] = []
    signatures: list[tuple[int, ...]] = []

    for post in posts:
        if post.url in seen_urls:
            continue
        shingles = char_shingles(post.text)
        sig = minhash_signature(shingles, num_perm=num_perm)
        is_near_dup = any(
            signature_similarity(sig, existing) >= similarity_threshold for existing in signatures
        )
        if is_near_dup:
            continue
        seen_urls.add(post.url)
        signatures.append(sig)
        kept.append(post)
    return kept
