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
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return False

    try:
        ip_obj = ipaddress.ip_address(hostname)
        return _is_public_ip(ip_obj)
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False

    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        if not _is_public_ip(ip_obj):
            return False

    return True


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
    )
