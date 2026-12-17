"""Small text helpers shared by data_prep, eval and the app. No models here."""
import re
from collections import Counter

# Unicode block -> script label. Script is a coarse proxy for language
# (Devanagari covers Hindi/Marathi/Nepali/etc., so the matrix is per SCRIPT, not per language).
_RANGES = [
    (0x0900, 0x097F, "Devanagari"),
    (0x0980, 0x09FF, "Bengali-Assamese"),
    (0x0A00, 0x0A7F, "Gurmukhi"),
    (0x0A80, 0x0AFF, "Gujarati"),
    (0x0B00, 0x0B7F, "Odia"),
    (0x0B80, 0x0BFF, "Tamil"),
    (0x0C00, 0x0C7F, "Telugu"),
    (0x0C80, 0x0CFF, "Kannada"),
    (0x0D00, 0x0D7F, "Malayalam"),
    (0x0600, 0x06FF, "Perso-Arabic"),
]


def script_of(text: str) -> str:
    counts = Counter()
    for ch in str(text):
        cp = ord(ch)
        for lo, hi, name in _RANGES:
            if lo <= cp <= hi:
                counts[name] += 1
                break
        else:
            if ch.isalpha() and cp < 0x250:
                counts["Latin"] += 1
    return counts.most_common(1)[0][0] if counts else "Unknown"


def clean_text(s) -> str:
    s = "" if s is None else str(s)
    s = re.sub(r"\s+", " ", s).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def norm_key(s: str) -> str:
    return re.sub(r"[^\w]+", " ", str(s).lower()).strip()
