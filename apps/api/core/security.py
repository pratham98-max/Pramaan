"""Security helpers: upload validation, privacy-safe hashing, and SSRF protection."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
from urllib.parse import urlparse


def hash_text(text: str, salt: str) -> str:
    """Return a salted SHA-256 hex digest without retaining raw content."""
    payload = f"{salt}:{text}".encode()
    return hashlib.sha256(payload).hexdigest()


def is_safe_public_url(url: str) -> bool:
    """Validate that a URL is HTTP(S) and does not resolve to private/loopback networks."""
    return public_address(url) is not None


def public_address(url: str) -> str | None:
    """The public IP address to connect to for an HTTP(S) URL, or None when it is not safe.

    Connect to this address, not to the name: a name can point somewhere else a moment later.
    """
    try:
        parsed = urlparse(url)
        _ = parsed.port  # raises on a port that is not a number
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return None

    try:
        ip_obj = ipaddress.ip_address(hostname)
        return hostname if _is_public_ip(ip_obj) else None
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except (OSError, UnicodeError):
        return None

    for entry in addr_info:
        try:
            ip_obj = ipaddress.ip_address(entry[4][0])
        except ValueError:
            return None
        if not _is_public_ip(ip_obj):
            return None

    return str(addr_info[0][4][0]) if addr_info else None


_NAT64_NET = ipaddress.IPv6Network("64:ff9b::/96")


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None:
            return _is_public_ip(ip_obj.ipv4_mapped)
        if ip_obj in _NAT64_NET:
            embedded_ipv4 = ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
            return _is_public_ip(embedded_ipv4)
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        # 100.64.0.0/10 (Tailscale, mobile networks, one cloud's metadata) is not "private" either.
        or not ip_obj.is_global
        or getattr(ip_obj, "is_site_local", False)  # old IPv6 private range, counted as global
    )
