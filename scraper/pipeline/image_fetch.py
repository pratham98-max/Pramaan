"""SSRF-safe image downloader and perceptual dHash computation."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

from apps.api.core.security import is_safe_public_url as is_public_http_url

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})


def compute_dhash(image_bytes: bytes, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (dHash) hex string from image bytes.

    Args:
        image_bytes: Encoded JPEG, PNG, or WebP bytes.
        hash_size: Grid width/height (default 8 -> 64-bit hash).

    Returns:
        16-character lowercase hex string.
    """
    with Image.open(BytesIO(image_bytes)) as img:
        gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = list(gray.getdata())
    bits = 0
    for row in range(hash_size):
        offset = row * (hash_size + 1)
        for col in range(hash_size):
            bits = (bits << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return f"{bits:0{hash_size * hash_size // 4}x}"


def download_and_hash_image(
    url: str,
    dest_path: Path,
    client: httpx.Client | None = None,
) -> str | None:
    """Download an image safely (<= 5 MB), save it without EXIF, and return its dHash.

    Args:
        url: Public HTTP(S) image URL.
        dest_path: Output file path inside data/raw/images/.
        client: Optional httpx.Client (useful for dependency injection in tests).

    Returns:
        Hex dHash string, or None if validation/download fails.
    """
    if not is_public_http_url(url):
        return None
    owns_client = client is None
    http = client or httpx.Client(timeout=5.0, follow_redirects=False)
    try:
        with http.stream("GET", url, headers={"Accept-Encoding": "identity"}) as resp:
            # 1 KB of nested gzip unpacks to gigabytes, and images are compressed already
            encoding = resp.headers.get("content-encoding", "").lower()
            if resp.status_code != 200 or re.search("gzip|deflate|br|zstd", encoding):
                return None
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype not in ALLOWED_CONTENT_TYPES:
                return None
            body = bytearray()
            for chunk in resp.iter_bytes():  # stop as soon as it is too big
                body += chunk
                if len(body) > MAX_IMAGE_BYTES:
                    return None
        raw = bytes(body)
        if not raw:
            return None
        dhash = compute_dhash(raw)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(BytesIO(raw)) as img:
            clean = Image.new(img.mode, img.size)
            clean.paste(img)
            clean.save(dest_path, format="PNG")
        return dhash
    finally:
        if owns_client:
            http.close()
