"""Turkish-aware text helpers."""

from __future__ import annotations

import re
import unicodedata

_TR_UPPER_MAP = str.maketrans({"I": "ı", "İ": "i"})
_TR_LOWER_MAP = str.maketrans({"i": "İ", "ı": "I"})
_ASCII_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def tr_lower(s: str) -> str:
    return s.translate(_TR_UPPER_MAP).lower()


def tr_upper(s: str) -> str:
    return s.translate(_TR_LOWER_MAP).upper()


def fold(s: str) -> str:
    """Lowercase, strip Turkish diacritics and collapse whitespace (for matching only)."""
    s = unicodedata.normalize("NFC", tr_lower(s)).translate(_ASCII_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.split())


def slugify(s: str, max_len: int = 60) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")
    return s[:max_len].rstrip("-")


def normalize_ws(s: str) -> str:
    s = s.replace(" ", " ").replace("​", "").replace("\xad", "")
    return " ".join(s.split())


_LOWER_WORDS = {"ve", "ile", "ilişkin", "için", "veya", "dair", "hakkında", "olarak", "ait"}


def tr_title(s: str) -> str:
    """Title-case an all-caps Turkish title ('YÜKSEKÖĞRETİM KANUNU' -> 'Yükseköğretim Kanunu')."""
    out = []
    for i, w in enumerate(s.split()):
        lw = tr_lower(w)
        if i > 0 and lw in _LOWER_WORDS:
            out.append(lw)
        else:
            out.append(tr_upper(lw[:1]) + lw[1:])
    return " ".join(out)
