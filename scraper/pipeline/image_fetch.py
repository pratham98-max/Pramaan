"""SSRF-safe image downloader and perceptual dHash computation."""

from __future__ import annotations

import ipaddress
import socket
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})


def is_public_http_url(url: str) -> bool:
    """Return True if URL uses HTTP(S) and resolves strictly to public IP addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        ip_obj = ipaddress.ip_address(host)
        return _is_public_ip(ip_obj)
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    return all(_is_public_ip(ipaddress.ip_address(info[4][0])) for info in infos)


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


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
        resp = http.get(url)
        if resp.status_code != 200:
            return None
        ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype not in ALLOWED_CONTENT_TYPES:
            return None
        raw = resp.content
        if not raw or len(raw) > MAX_IMAGE_BYTES:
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
