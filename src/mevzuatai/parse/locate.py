"""Map parsed articles to PDF pages and coordinates (for page jumps and highlighting)."""

from __future__ import annotations

import re
from pathlib import Path

from mevzuatai.core.models import Article
from mevzuatai.core.text import fold

_DASH = r"\s*(?:[–—\-−]|\.(?!\d))"


def _header_pattern(number: str) -> re.Pattern[str] | None:
    if m := re.fullmatch(r"X\w+-(.+)", number):
        number = m.group(1)
    if number.startswith("G0.") or not re.match(r"^[GE]?\d", number):
        return None  # unnumbered / item-style / sections: no "Madde N" header to find
    prefix = ""
    n = number
    if number.startswith("G"):
        prefix, n = r"gecici\s+", number[1:]
    elif number.startswith("E"):
        prefix, n = r"ek\s+", number[1:]
    base, _, suffix = n.partition("/")
    suf = rf"\s*/\s*{fold(suffix)}" if suffix else ""
    return re.compile(rf"(?<![a-z]){prefix}madde\s+{base}{suf}{_DASH}")


def locate_articles(pdf_path: Path, articles: list[Article]) -> int:
    """Fill page_start/page_end/bbox from the PDF. Returns number of located articles.

    Articles are located in document order: each header is searched from the page of the
    previous header onwards, which avoids matching cross-references like "madde 5 –" text.
    """
    import pymupdf

    located = 0
    with pymupdf.open(pdf_path) as doc:
        pages = [fold(p.get_text("text")) for p in doc]
        cursor = 0
        starts: list[int | None] = []
        for a in articles:
            pat = _header_pattern(a.number)
            if pat is None:
                starts.append(None)
                continue
            found = None
            for pno in range(cursor, len(pages)):
                if pat.search(pages[pno]):
                    found = pno
                    break
            starts.append(found)
            if found is not None:
                cursor = found
                located += 1
                a.page_start = found + 1
                # Coordinates of the header line for highlighting.
                label = (
                    "Geçici "
                    if a.number.startswith("G")
                    else "Ek "
                    if a.number.startswith("E")
                    else ""
                )
                num = re.sub(r"^X\w+-", "", a.number).lstrip("GE")
                for needle in (
                    f"MADDE {num}",
                    f"Madde {num}",
                    f"{label}Madde {num}",
                    f"{label.upper()}MADDE {num}",
                ):
                    rects = doc[found].search_for(needle)
                    if rects:
                        r = rects[0]
                        a.bbox = [r.x0, r.y0, r.x1, r.y1]
                        break
        # page_end = page before the next located article (or same page).
        next_start: int | None = None
        for a, s in zip(reversed(articles), reversed(starts), strict=True):
            if s is None:
                continue
            a.page_end = max(s + 1, next_start if next_start is not None else s + 1)
            next_start = s + 1
    return located
