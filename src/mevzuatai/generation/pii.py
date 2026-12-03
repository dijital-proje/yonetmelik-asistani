"""Mask personal data before logging (KVKK). Conservative patterns; better over-mask than leak."""

from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[E-POSTA]"),
    (re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), "[TC_KIMLIK]"),
    (
        re.compile(r"(?<!\d)(?:\+?90[\s-]?)?0?5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"),
        "[TELEFON]",
    ),
    (
        re.compile(r"(?i)(öğrenci\s*(?:no|numaram|numarası|numarasi)\s*[:=]?\s*)\w+"),
        r"\1[OGRENCI_NO]",
    ),
    (re.compile(r"(?<!\d)\d{8,10}(?!\d)"), "[NUMARA]"),
    (
        re.compile(
            r"(?i)\b(adım|ismim|benim adım)\s+[A-ZÇĞİÖŞÜ][\wçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][\wçğıöşü]+)?"
        ),
        r"\1 [AD]",
    ),
]


def mask_pii(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text
