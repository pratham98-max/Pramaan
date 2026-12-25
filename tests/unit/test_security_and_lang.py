"""Unit tests for language detection, normalization, and SSRF URL validation."""

from __future__ import annotations

from apps.api.core.lang import detect_language, normalize_text
from apps.api.core.security import hash_text, is_safe_public_url


def test_detect_language_scripts() -> None:
    assert detect_language("पुणे शहरात आज पाऊस झाला आहे.") == "mr"
    assert detect_language("आज दिल्ली में मौसम साफ है।") == "hi"
    assert detect_language("சென்னையில் இன்று மழை பெய்தது.") == "ta"
    assert detect_language("কলকাতায় আজ বৃষ্টি হয়েছে।") == "bn"
    assert detect_language("Official statement released today.") == "en"
    # One Tamil letter in an English post does not make it Tamil.
    assert detect_language("Official statement released today by the ministry \u0b85") == "en"
    # A long link does not outvote a short Hindi post.
    hindi = "\u092f\u0939 \u0916\u092c\u0930 \u091d\u0942\u0920\u0940 \u0939\u0948"
    assert (
        detect_language(f"{hindi} https://example.com/fake-news-about-the-election-results") == "hi"
    )


def test_marathi_and_hindi_told_apart_by_grammar_not_place_names() -> None:
    # No word from a short fixed list: the "-ल्याने" ending makes it Marathi.
    assert detect_language("गरम पाणी प्यायल्याने कोरोना विषाणू मरतो") == "mr"
    # "का" ends a Marathi question; it is not the Hindi possessive here.
    assert detect_language("महाराष्ट्रात गुटख्यात कोरोनाचा विषाणू सापडला का? वाचा सत्य") == "mr"
    # A Marathi city in a Hindi sentence stays Hindi.
    assert detect_language("मुंबई पुलिस के नाम से वायरल ऑडियो क्लिप फ़र्ज़ी है") == "hi"


def test_normalize_text_nfc() -> None:
    raw = "  caf\u0065\u0301  "
    assert normalize_text(raw) == "caf\u00e9"
    # A browser sends a line break as two characters; the popup's limit counts one.
    assert normalize_text("a\r\nb") == "a\nb"


def test_hash_text_is_salted_and_deterministic() -> None:
    h1 = hash_text("hello", "salt-a")
    h2 = hash_text("hello", "salt-a")
    h3 = hash_text("hello", "salt-b")
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64


def test_ssrf_guard_blocks_private_and_loopback() -> None:
    assert is_safe_public_url("http://localhost:8000/test") is False
    assert is_safe_public_url("http://127.0.0.1/admin") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("http://10.0.0.1/internal") is False
    assert is_safe_public_url("file:///etc/passwd") is False
    assert is_safe_public_url("https://8.8.8.8/dns") is True
    assert is_safe_public_url("https://[64:ff9b::194.195.112.127]/fact-check") is True
    assert is_safe_public_url("https://[64:ff9b::127.0.0.1]/admin") is False
    assert is_safe_public_url("https://[64:ff9b::10.0.0.1]/internal") is False
    assert is_safe_public_url("https://[::ffff:127.0.0.1]/admin") is False
