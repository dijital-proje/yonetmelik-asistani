"""Text-unit extraction from HTML / PDF / DOCX.

A *unit* is roughly one typographic paragraph. The structural parser works on units and is
format-agnostic, so each extractor only has to produce clean paragraph-like strings.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from mevzuatai.core.text import normalize_ws

log = logging.getLogger(__name__)

_FOOTNOTE_REF = re.compile(r"\[\d{1,4}\]")

# Lines that start a new unit in PDF text even without indentation.
_UNIT_START = re.compile(
    r"^(?:"
    r"(?:GEÇİCİ|EK|Geçici|Ek)\s+(?:MADDE|Madde)\s+\d+"
    r"|(?:MADDE|Madde)\s+\d+"
    r"|\(\d{1,2}\)\s"
    r"|[a-zçğıöşü]{1,2}\)\s"
    r"|\d{1,2}\)\s"
    r"|[A-ZÇĞİÖŞÜ ]+(?:BÖLÜM|KISIM)\b"
    r")"
)


@dataclass
class Unit:
    text: str
    page: int | None = None  # 1-based
    bbox: tuple[float, float, float, float] | None = None
    bold: bool = False
    meta: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------------- HTML
def units_from_html(html: str | bytes) -> list[Unit]:
    """Word-exported HTML (mevzuat.gov.tr iframe, Resmî Gazete pages) -> units."""
    if isinstance(html, bytes):
        try:
            html_str = html.decode("utf-8")
        except UnicodeDecodeError:
            html_str = html.decode("cp1254", errors="replace")
    else:
        html_str = html
    # mevzuat.gov.tr serves an HTML fragment (no <html>/<body>); lxml mangles it.
    soup = BeautifulSoup(html_str, "html.parser")
    for el in soup(["script", "style", "head"]):
        el.decompose()
    # Footnote bodies (Word: <div id=ftn1>, or everything after the first <hr> inside a
    # footnote container) are commentary, not legal text.
    for div in soup.find_all("div", id=re.compile(r"^ftn\d+")):
        div.decompose()
    for a in soup.find_all("a", href=re.compile(r"^#_ftn")):
        a.decompose()

    units: list[Unit] = []
    blocks = soup.find_all(["p", "h1", "h2", "h3", "h4", "li", "td"])
    for el in blocks:
        if not isinstance(el, Tag):
            continue
        # Skip containers whose text is emitted by nested blocks (e.g. <td><p>..</p></td>).
        if el.name in ("td", "li") and el.find(["p", "li"]):
            continue
        text = normalize_ws(_FOOTNOTE_REF.sub("", el.get_text(" ")))
        if not text:
            continue
        bold_text = "".join(b.get_text() for b in el.find_all(["b", "strong"]))
        bold = len(normalize_ws(bold_text)) >= 0.8 * len(text)
        units.append(Unit(text=text, bold=bold))
    return units


# --------------------------------------------------------------------------- PDF
@dataclass
class _Line:
    text: str
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    bold: bool


def pdf_text_chars(path: Path) -> tuple[int, int]:
    """(pages, total extracted characters) - used to detect scanned PDFs."""
    import pymupdf

    with pymupdf.open(path) as doc:
        return doc.page_count, sum(len(p.get_text("text").strip()) for p in doc)


# Page numbers and the document-control box some universities print on the first page.
_PAGE_FURNITURE = re.compile(
    r"\d{1,4}|\d{1,3} / \d{2,3}|Sayfa\s*:?\s*\d+\s*/\s*\d+"
    r"|(?:Senato Karar No|İlk Yayın Tarihi|Revizyon Tarihi|Revizyon No)\s*:?\s*[\d./-]*"
)


def _pdf_lines(path: Path) -> list[_Line]:
    import pymupdf

    out: list[_Line] = []
    with pymupdf.open(path) as doc:
        for pno, page in enumerate(doc, start=1):
            height = page.rect.height
            raw: list[_Line] = []
            d = page.get_text("dict")
            for block in d["blocks"]:
                for line in block.get("lines", []):
                    spans = [s for s in line["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    text = normalize_ws("".join(s["text"] for s in line["spans"]))
                    x0, y0, x1, y1 = line["bbox"]
                    bold = all(("Bold" in s["font"]) or (s["flags"] & 16) for s in spans)
                    raw.append(_Line(text, pno, x0, y0, x1, y1, bold))
            # Justified text is sometimes emitted word-by-word as separate "lines" on the
            # same baseline; merge fragments whose vertical extents overlap.
            raw.sort(key=lambda ln: (round(ln.y0), ln.x0))
            merged: list[_Line] = []
            for ln in raw:
                last = merged[-1] if merged else None
                if last and abs(ln.y0 - last.y0) < 2.5 and ln.x0 >= last.x1 - 1:
                    last.text = f"{last.text} {ln.text}"
                    last.x1 = max(last.x1, ln.x1)
                    last.y1 = max(last.y1, ln.y1)
                    last.bold = last.bold and ln.bold
                else:
                    merged.append(ln)
            for ln in merged:
                # Drop running headers/footers and bare page numbers.
                if (ln.y0 < 0.04 * height or ln.y1 > 0.96 * height) and len(ln.text) < 60:
                    continue
                if _PAGE_FURNITURE.fullmatch(ln.text):
                    continue
                out.append(ln)
        pages = doc.page_count
    return drop_running_lines(out, pages)


def drop_running_lines(lines: list[_Line], pages: int) -> list[_Line]:
    """Headers and footers outside the narrow margins: the same text at the same height on at
    least three pages and on more than half of them."""
    seen: dict[tuple[str, int], set[int]] = {}
    for ln in lines:
        seen.setdefault((ln.text, round(ln.y0 / 5)), set()).add(ln.page)
    running = {k for k, on in seen.items() if len(on) >= 3 and 2 * len(on) > pages}
    return [ln for ln in lines if (ln.text, round(ln.y0 / 5)) not in running]


def units_from_pdf(path: Path) -> list[Unit]:
    """Merge PDF lines into paragraph units using markers and first-line indentation."""
    lines = _pdf_lines(path)
    if not lines:
        return []
    # Left margin = most common x0 (rounded).
    from collections import Counter

    margin = Counter(round(ln.x0) for ln in lines).most_common(1)[0][0]
    right = Counter(round(ln.x1) for ln in lines if len(ln.text) > 40).most_common(1)
    right_edge = right[0][0] if right else max(ln.x1 for ln in lines)

    units: list[Unit] = []
    cur: list[_Line] = []

    def flush() -> None:
        if not cur:
            return
        text = normalize_ws(" ".join(ln.text for ln in cur))
        first = cur[0]
        units.append(
            Unit(
                text=_FOOTNOTE_REF.sub("", text).strip(),
                page=first.page,
                bbox=(first.x0, first.y0, max(ln.x1 for ln in cur), cur[-1].y1),
                bold=all(ln.bold for ln in cur),
            )
        )
        cur.clear()

    prev: _Line | None = None
    for ln in lines:
        new_unit = False
        if prev is None:
            new_unit = True
        else:
            indented = ln.x0 - margin > 12
            prev_short = prev.x1 < right_edge - 40  # previous line ended early
            gap = ln.page == prev.page and (ln.y0 - prev.y1) > 0.9 * (prev.y1 - prev.y0)
            style_change = ln.bold != prev.bold
            if _UNIT_START.match(ln.text) or indented or prev_short or gap or style_change:
                new_unit = True
        if new_unit:
            flush()
        cur.append(ln)
        prev = ln
    flush()
    return [u for u in units if u.text]


# --------------------------------------------------------------------------- OCR
_OCR_PERCENT = re.compile(r"(?<!\S)(?:9o|%o|[“\"]e)\s+(?=\d)")  # Tesseract's readings of "%"
_INLINE_ARTICLE = re.compile(r"(?<!GEÇİCİ)(?<!EK)\s+(?=MADDE\s+\d+\s*[-–]\s*\(1\))")


_PARA_NO = re.compile(r"(?P<first>(?:(?:GEÇİCİ|EK)\s+)?MADDE\s+\d+\s*[-–]\s*)?\((?P<n>\d{1,2})\)")


def tidy_ocr_units(units: list[Unit]) -> list[Unit]:
    """Repair what the page segmentation of scanned decrees gets wrong: a misread percent sign,
    an article header glued to its title, and a title broken into several units."""
    out: list[Unit] = []
    for u in units:
        for part in _INLINE_ARTICLE.split(_OCR_PERCENT.sub("% ", u.text)):
            out.append(replace(u, text=part))
    i = 1
    while i < len(out):
        if re.match(r"(?:(?:GEÇİCİ|EK)\s+)?MADDE\s+\d", out[i].text):
            k = i - 1
            while k > 0 and out[k].text[:1].islower() and out[k - 1].text[-1:].isalpha():
                out[k - 1] = replace(out[k - 1], text=f"{out[k - 1].text} {out[k].text}")
                del out[k]
                k -= 1
                i -= 1
        i += 1
    # "(4) ... (9) ... (6)": the number between is 5.
    paras = [(k, m) for k, u in enumerate(out) if (m := _PARA_NO.match(u.text))]
    last = 0
    for j, (k, m) in enumerate(paras):
        n = int(m.group("n"))
        following = int(paras[j + 1][1].group("n")) if j + 1 < len(paras) else None
        if not m.group("first") and n != last + 1 and following == last + 2:
            n = last + 1
            out[k] = replace(out[k], text=f"({n}){out[k].text[m.end() :]}")
        last = n
    return out


def units_from_ocr(path: Path, lang: str = "tur", dpi: int = 300) -> tuple[list[Unit], float]:
    """OCR a scanned PDF with Tesseract. Returns (units, mean word confidence 0-100)."""
    import io

    import pymupdf
    import pytesseract
    from PIL import Image

    units: list[Unit] = []
    confs: list[float] = []
    with pymupdf.open(path) as doc:
        for pno, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
            scale = 72.0 / dpi
            paras: dict[tuple[int, int], list[int]] = {}
            for i, word in enumerate(data["text"]):
                if not word.strip():
                    continue
                c = float(data["conf"][i])
                if c >= 0:
                    confs.append(c)
                paras.setdefault((data["block_num"][i], data["par_num"][i]), []).append(i)
            for idxs in paras.values():
                text = normalize_ws(" ".join(data["text"][i] for i in idxs))
                x0 = min(data["left"][i] for i in idxs) * scale
                y0 = min(data["top"][i] for i in idxs) * scale
                x1 = max(data["left"][i] + data["width"][i] for i in idxs) * scale
                y1 = max(data["top"][i] + data["height"][i] for i in idxs) * scale
                units.append(Unit(text=text, page=pno, bbox=(x0, y0, x1, y1)))
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return tidy_ocr_units(units), mean_conf


# --------------------------------------------------------------------------- DOCX
def units_from_docx(path: Path) -> list[Unit]:
    import docx

    d = docx.Document(str(path))
    units = []
    for p in d.paragraphs:
        text = normalize_ws(p.text)
        if not text:
            continue
        runs = [r for r in p.runs if r.text.strip()]
        bold = bool(runs) and all(bool(r.bold) for r in runs)
        units.append(Unit(text=text, bold=bold))
    for table in d.tables:
        for row in table.rows:
            text = normalize_ws(" | ".join(c.text for c in row.cells))
            if text:
                units.append(Unit(text=text))
    return units
