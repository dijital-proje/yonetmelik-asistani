"""Smallest self-contained rules of a university regulation, for quoting them verbatim."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mevzuatai.core.models import Article
from mevzuatai.core.text import fold
from mevzuatai.parse.structure import strip_notes

MAX_UNIT = 500  # characters; longer paragraphs are divided into clauses or sentences
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ])")
# A sentence opening like this only makes sense together with the one before it.
_LEANS = re.compile(r"^(bu|bunlar|bunun|ancak|ayrica|aksi|ayni|soz konusu|soyle)\b")


@dataclass(frozen=True)
class QuoteUnit:
    para: str  # citation label: "3" or "6/b. f"
    text: str


def _tidy(text: str) -> str:
    return re.sub(r"^\(\d+\)\s*", "", " ".join(strip_notes(text).split()))


def quote_units(a: Article) -> list[QuoteUnit]:
    out: list[QuoteUnit] = []
    for p in a.paragraphs:
        para = p.label or str(p.number)
        text = _tidy(p.text)
        if not text:
            continue
        if len(text) <= MAX_UNIT:
            out.append(QuoteUnit(para, text))
            continue
        lines = [_tidy(x) for x in p.text.split("\n")]
        items = [(m.group(1), x) for x in lines if (m := re.match(r"^([a-zçğıöşü]{1,2})\)\s", x))]
        if len(items) >= 2:
            lead = lines[0] if not re.match(r"^[a-zçğıöşü]{1,2}\)\s", lines[0]) else ""
            out += [QuoteUnit(f"{para}/b. {c}", f"{lead} {x}".strip()) for c, x in items]
            continue
        sentences: list[str] = []
        for s in _SENTENCE.split(text):
            if sentences and _LEANS.match(fold(s)):
                s = f"{sentences[-1]} {s}"
                if fold(s[len(sentences[-1]) :]).startswith("ancak"):
                    sentences.pop()  # never quote a rule without its exception
            sentences.append(s)
        out += [QuoteUnit(para, s) for s in sentences]
    return out
