"""Unicode normalization and lightweight script-based language detection."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

SupportedLang = Literal["en", "mr", "hi", "ta", "bn"]

# Python's \w drops Indic vowel signs and splits words, so include those blocks
# (all of Devanagari except the danda punctuation U+0964/U+0965).
WORD_RE = re.compile(r"[\w\u0900-\u0963\u0966-\u097F\u0980-\u09FF\u0B80-\u0BFF\u200c\u200d]+")

# Grammar words, not place names: Hindi posts mention Mumbai too. Not here: का and की
# (Marathi uses both), ही and होता (both languages). Measured on Fact Crescendo Marathi
# and Hindi fact-check headlines: Marathi 98.7%, Hindi 100% (was 80.9% and 98.8%).
# ponytail: word lists; use a language-ID model (fastText) if they misfire.
_HINDI_WORDS = frozenset(
    "है हैं था थी थे में के को से ने नहीं और यह ये वह वो इस उस लिए भी किया गया गई गए "
    "हुआ हुई हुए रहा रही रहे क्या कि साथ बाद अपने हम आप जो जब अब सकता दिया लिया पानी "
    "बताकर".split()
)
_MARATHI_WORDS = frozenset(
    "आहे आहेत नाही नाहीत आणि व तर पण होते झाला झाली झाले केले केला केली म्हणून असे असा "
    "अशी आता येथे तेथे मध्ये साठी नये नका आला आली आले गेला गेली गेले दिला दिली दिले "
    "सांगितले म्हटले खोटा खोटी खोटे खरा खरी खरे पाणी हा हे होतो नव्हे नव्हते नेमके किती "
    "काय कोण वाचा पाहा खरंच".split()
)
_MARATHI_ENDINGS = (
    "ल्याने", "च्या", "ण्यात", "ण्यास", "ण्याचा", "ण्याची", "ण्याचे", "ांनी", "ांचा", "ांची",
    "ांचे", "तात", "णार", "मध्ये", "ाचा", "ाची", "ाचे", "ल्यास", "तील",
)  # fmt: skip


# Everyday Hindi and Marathi words in English letters. Not here: words that are also English
# ("the", "to", "me", "hum", "are").
_ROMANISED_WORDS = frozenset(
    "hai hain nahi nahin nhi kya kyu kyun aur ka ki ke ko se mein raha rahi rahe gaya gayi hua hui "
    "hota hoti karo karne karna kiya diya liye wala wale jata jati jaata jaati sakta sakti yeh woh "
    "aaj sabhi logon ahe aahe ahet aahet nahit ani aani madhe zala zali zale kela keli hota "
    "karnyat mhanun sathi hoto hote paani pani".split()
)


def is_romanised_indic(text: str) -> bool:
    """Whether a post in English letters is really Hindi or Marathi ("garam paani peene se")."""
    words = re.findall(r"[a-z]+", text.lower())
    common = {w for w in words if w in _ROMANISED_WORDS}
    return len(common) >= 2 and sum(w in common for w in words) >= 0.15 * len(words)


def is_marathi(text: str) -> bool:
    """Return True when Devanagari text has more Marathi than Hindi grammar words."""
    words = WORD_RE.findall(text)
    marathi: int = sum(
        w in _MARATHI_WORDS or w.endswith(_MARATHI_ENDINGS) or "ळ" in w for w in words
    )
    hindi: int = sum(w in _HINDI_WORDS for w in words)
    return marathi > hindi


def normalize_text(text: str) -> str:
    """Normalize input text to Unicode NFC and trim outer whitespace.

    A browser sends every line break as two characters, which the popup counts as one.
    """
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n")).strip()


def detect_language(text: str) -> SupportedLang:
    """Detect the language among en, mr, hi, ta, bn from its script (see is_marathi)."""
    devanagari_count = 0
    tamil_count = 0
    bengali_count = 0
    latin_count = 0

    # A link is Latin whatever the post's language, so it does not count.
    for ch in re.sub(r"(?:https?://|www\.)\S+", " ", text):
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            devanagari_count += 1
        elif 0x0B80 <= code <= 0x0BFF:
            tamil_count += 1
        elif 0x0980 <= code <= 0x09FF:
            bengali_count += 1
        elif ch.isascii() and ch.isalpha():
            latin_count += 1

    # The script with the most letters wins, so a stray character does not decide it.
    indic = max(tamil_count, bengali_count, devanagari_count)
    if indic == 0 or latin_count > indic:
        return "en"
    if tamil_count == indic:
        return "ta"
    if bengali_count == indic:
        return "bn"
    return "mr" if is_marathi(text) else "hi"
