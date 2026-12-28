"""Smallest self-contained rules of a university regulation, for quoting them verbatim."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mevzuatai.core.models import Article, Paragraph
from mevzuatai.core.text import fold
from mevzuatai.parse.structure import strip_notes

MIN_UNIT = 15  # what is left of repealed clauses ("b)", "Mülga") is not a rule
MAX_UNIT = 500  # characters; longer paragraphs are divided into clauses or sentences
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ])")
# Blank forms are appended to some directives and end up in their last article.
_FORM = re.compile(r"Adı\s+Soyadı|İmza\s*:|\.{8,}|…{3,}")
# A sentence opening like this only makes sense together with the one before it.
_LEANS = re.compile(r"^(bu|bunlar|bunun|ancak|ayrica|aksi|ayni|soz konusu|soyle)\b")


@dataclass(frozen=True)
class QuoteUnit:
    para: str  # citation label: "3" or "6/b. f"
    text: str


def _tidy(text: str) -> str:
    # "(3) ..." and the "c. ..." paragraphs of the Higher Education Law
    text = re.sub(
        r"\b\d+\)\s+(?=\d+\)\s)", "", " ".join(strip_notes(text).split())
    )  # annulled items
    return re.sub(r"^(?:\(\d+\)|[a-zçğıöşü]\.)\s*", "", text)


def _joined(a: Article) -> list[Paragraph]:
    """Paragraphs of the article. One that opens in lower case is really the end of the one
    before it (a list in between broke it off)."""
    out: list[Paragraph] = []
    for p in a.paragraphs:
        if out and re.match(r"[a-zçğıöşü]{3}", p.text):
            out[-1] = out[-1].model_copy(update={"text": f"{out[-1].text.rstrip()} {p.text}"})
        else:
            out.append(p)
    return out


def whole_paragraph(a: Article, para: str) -> str | None:
    return next((_tidy(p.text) for p in _joined(a) if (p.label or str(p.number)) == para), None)


def quote_units(a: Article) -> list[QuoteUnit]:
    out: list[QuoteUnit] = []
    for p in _joined(a):
        para = p.label or str(p.number)
        if m := _FORM.search(p.text):
            p = p.model_copy(update={"text": p.text[: m.start()]})
        text = _tidy(p.text)
        if not text:
            continue
        if len(text) <= MAX_UNIT:
            out.append(QuoteUnit(para, text))
            continue
        lines = [_tidy(x) for x in p.text.split("\n")]
        items: list[tuple[str, str]] = []
        for x in lines:
            if m := re.match(r"^([a-zçğıöşü]{1,2})\)\s", x):
                items.append((m.group(1), x))
            elif items and x:  # sub-items ("1) ...") belong to the clause above them
                items[-1] = (items[-1][0], f"{items[-1][1]} {x}")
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
    return [u for u in out if len(u.text) >= MIN_UNIT]
