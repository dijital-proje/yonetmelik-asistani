"""Rule-based structural parser for Turkish legislation.

Recognises:
- sections:      ``BİRİNCİ BÖLÜM`` (+ following title line), ``KISIM``
- articles:      ``MADDE 5 –``, ``Madde 5-``, ``GEÇİCİ MADDE 1 –``, ``EK MADDE 3 –``, ``MADDE 5/A –``
- paragraphs:    ``(1)``, ``(2)`` ... or, in older laws, unnumbered paragraphs (implicit numbers)
- clauses:       ``a)``, ``b)``, ``ç)`` ...   sub-clauses: ``1)``, ``2)`` ...
- notes:         ``(Değişik: …)``, ``(Mülga: …)``, ``(Ek: …)``, ``(İptal: …)``

Input is a list of :class:`~mevzuatai.parse.units.Unit`; output is a list of
:class:`~mevzuatai.core.models.Article`. The parser has no I/O and no project dependencies
beyond the data model, so it can be reused on its own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from mevzuatai.core.models import AmendmentNote, Article, Clause, Paragraph, SubClause
from mevzuatai.core.text import fold
from mevzuatai.parse.units import Unit

DASH = r"[–—\-−]"
ARTICLE_RE = re.compile(
    rf"^(?P<kind>(?:GEÇİCİ|Geçici|geçici|EK|Ek|ek)\s+)?(?:MADDE|Madde|madde)\s*(?P<no>\d+)?"
    rf"(?:\s*/\s*(?P<suffix>[A-ZÇĞİÖŞÜ]))?\s*(?:{DASH}|\.(?!\d)|(?=\(1\)))\s*(?P<rest>.*)$",
    re.S,
)
SECTION_RE = re.compile(
    r"^(?:(?P<ord>[A-ZÇĞİÖŞÜ]+(?:\s+[A-ZÇĞİÖŞÜ]+)?)\s+(?P<kind>BÖLÜM|KISIM)|(?:BÖLÜM|KISIM)\s+\d+)\s*(?P<rest>.*)$"
)
PARA_RE = re.compile(r"^\((?P<n>\d{1,2})\)\s*(?P<rest>.*)$", re.S)
CLAUSE_RE = re.compile(r"^(?P<l>[a-zçğıöşü]{1,2})\)\s*(?P<rest>.*)$", re.S)
LETTER_PARA_RE = re.compile(r"^(?P<l>[a-zçğıöşü])\.\s+(?P<rest>\S.*)$", re.S)
SUBCLAUSE_RE = re.compile(r"^(?P<l>\d{1,2})\)\s*(?P<rest>.*)$", re.S)
NOTE_RE = re.compile(
    r"\((?P<kind>Değişik|Mülga|Ek|İptal|Yeniden düzenleme|Yürürlükten kaldırma)"
    r"(?P<scope>[^:()]{0,80}):\s*(?P<body>[^()]*(?:\([^()]*\)[^()]*)*)\)",
    re.I,
)
DATE_RE = re.compile(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})")
RG_REF_RE = re.compile(r"RG\s*-\s*\d{1,2}/\d{1,2}/\d{4}\s*-\s*\d+(?:\s*\(\w+\))?")

# Units that mark the end of the legal body (amendment tables, signature blocks).
END_MARKERS = (
    "yonetmeligin yayimlandigi resmi gazete",
    "yonergenin yayimlandigi",
    "kanunun yayimlandigi resmi gazete",
    "kanuna ek ve degisiklik getiren mevzuatin",
    "yururluge giris tarihini gosterir liste",
    "ek ve degisiklik getiren mevzuatin",
    "gosterir liste",
)

_KIND_MAP = {"değişik": "degisik", "mülga": "mulga", "ek": "ek", "iptal": "iptal"}


def parse_notes(text: str) -> list[AmendmentNote]:
    out = []
    for m in NOTE_RE.finditer(text):
        kind_raw = m.group("kind").lower().replace("i̇", "i")
        kind = _KIND_MAP.get(kind_raw, "degisik" if "düzen" in kind_raw else "mulga")
        body = m.group("body")
        d = DATE_RE.search(body)
        note_date = None
        if d:
            try:
                note_date = date(int(d.group(3)), int(d.group(2)), int(d.group(1)))
            except ValueError:
                note_date = None
        ref = RG_REF_RE.search(body)
        out.append(
            AmendmentNote(
                kind=kind,
                raw=m.group(0),
                note_date=note_date,
                reference=ref.group(0) if ref else body.strip()[:80],
            )
        )
    return out


def strip_notes(text: str) -> str:
    return " ".join(NOTE_RE.sub(" ", text).split())


def article_number(kind: str | None, no: str | None, suffix: str | None) -> str | None:
    k = fold(kind or "").strip()
    prefix = "G" if k.startswith("gecici") else "E" if k.startswith("ek") else ""
    if no is None:
        # Unnumbered "Geçici Madde –" (common in amending laws); plain "Madde –" is not a header.
        return f"{prefix}0" if prefix == "G" else None
    return f"{prefix}{no}" + (f"/{suffix}" if suffix else "")


# "4/11/1981 TARİHLİ 2547 SAYILI ANA KANUNA İŞLENEMEYEN HÜKÜMLER" and its sub-headings
# "2) 17/8/1983 Tarihli ve 2880 Sayılı Kanunun geçici maddeleri."
_FOREIGN_BLOCK = "islenemeyen hukumler"
_FOREIGN_LAW_RE = re.compile(
    r"^\d{1,3}\s*[)\-–.]\s.*?(\d{3,4})\s*say[ıi]l[ıi]\s+(?:kanun|kanun hükmünde kararname|khk)",
    re.I,
)


def _is_title_candidate(u: Unit) -> bool:
    t = u.text.strip()
    if not t or len(t) > 160:
        return False
    if ARTICLE_RE.match(t) or SECTION_RE.match(t) or PARA_RE.match(t) or CLAUSE_RE.match(t):
        return False
    return not t.endswith((".", ";", ","))


@dataclass
class _Draft:
    number: str
    title: str | None
    section: str | None
    first: Unit
    body: list[Unit] = field(default_factory=list)


def _split_articles(units: list[Unit]) -> tuple[list[_Draft], list[Unit]]:
    """Return article drafts and the preamble (units before the first article)."""
    drafts: list[_Draft] = []
    preamble: list[Unit] = []
    section: str | None = None
    pending_section: str | None = None
    foreign = False  # inside "ana kanuna işlenemeyen hükümler"
    foreign_law: str | None = None
    unnumbered = 0
    i = 0
    while i < len(units):
        u = units[i]
        t = u.text.strip()
        ft = fold(t)
        if any(m in ft for m in END_MARKERS):
            break
        if _FOREIGN_BLOCK in ft and len(t) < 200:
            foreign, foreign_law = True, None
            section = t
            i += 1
            continue
        if foreign and (fm := _FOREIGN_LAW_RE.match(t)):
            foreign_law = fm.group(1)
            section = f"Ana kanuna işlenemeyen hükümler – {t.rstrip('.')}"
            i += 1
            continue
        sm = SECTION_RE.match(t)
        if sm and t.isupper():
            pending_section = t
            # The section title is usually the next unit.
            nxt = units[i + 1] if i + 1 < len(units) else None
            if nxt and _is_title_candidate(nxt) and not ARTICLE_RE.match(nxt.text):
                nn = units[i + 2] if i + 2 < len(units) else None
                # If the next-next unit is an article header, nxt is the article title, not
                # the section title (e.g. "BİRİNCİ BÖLÜM / Amaç / MADDE 1").
                if not (nn and ARTICLE_RE.match(nn.text.strip())):
                    pending_section = f"{t} – {nxt.text.strip()}"
                    i += 1
            section = pending_section
            i += 1
            continue
        am = ARTICLE_RE.match(t)
        if am:
            title = None
            container = drafts[-1].body if drafts else preamble
            if container and _is_title_candidate(container[-1]):
                title = container.pop().text.strip().rstrip(":").strip()
            number = article_number(am.group("kind"), am.group("no"), am.group("suffix"))
            if number is None:
                (drafts[-1].body if drafts else preamble).append(u)
                i += 1
                continue
            if number == "G0":
                unnumbered += 1
                number = f"G0.{unnumbered}"
            if foreign:
                number = f"X{foreign_law or '?'}-{number}"
            rest = am.group("rest").strip()
            first = Unit(text=rest, page=u.page, bbox=u.bbox, bold=u.bold)
            drafts.append(_Draft(number=number, title=title, section=section, first=first))
            i += 1
            continue
        (drafts[-1].body if drafts else preamble).append(u)
        i += 1
    return drafts, preamble


def _build_paragraphs(first: Unit, body: list[Unit]) -> tuple[list[Paragraph], bool]:
    """Group body units into paragraphs/clauses. Returns (paragraphs, numbered_style)."""
    units = ([first] if first.text else []) + body
    # Leading notes on the first unit ("(Değişik: ...) (1) ...") must not hide "(1)".
    # Numbered style iff the first non-note content starts with "(1)".
    numbered = False
    for u in units[:2]:
        content = strip_notes(u.text)
        if content:
            numbered = bool(PARA_RE.match(content))
            break

    paras: list[Paragraph] = []

    def new_para(n: int, text: str, explicit: bool, label: str | None = None) -> Paragraph:
        p = Paragraph(
            number=n, text=text, explicit=explicit, label=label, amendments=parse_notes(text)
        )
        paras.append(p)
        return p

    cur: Paragraph | None = None
    for idx, u in enumerate(units):
        t = u.text.strip()
        if not t:
            continue
        if idx == 0 and not strip_notes(t):
            continue  # article-level note only, e.g. "(Değişik: 13/2/2011-6111/171 md.)"
        probe = strip_notes(t) if idx == 0 else t
        pm = PARA_RE.match(probe)
        cm = CLAUSE_RE.match(t)
        sm = SUBCLAUSE_RE.match(t)
        if numbered and pm and (cur is None or int(pm.group("n")) == cur.number + 1 or cur is None):
            cur = new_para(int(pm.group("n")), t, True)
        elif cm and cur is not None:
            cur.clauses.append(Clause(label=cm.group("l"), text=t))
            cur.text += "\n" + t
        elif (sm or (pm and not numbered)) and cur is not None and cur.clauses:
            label = (sm or pm).group("l" if sm else "n")  # type: ignore[union-attr]
            cur.clauses[-1].sub_clauses.append(SubClause(label=label, text=t))
            cur.text += "\n" + t
        elif numbered:
            if cur is None:
                cur = new_para(1, t, False)
            else:  # continuation line (e.g. "ifade eder." after a clause list)
                cur.text += "\n" + t
                cur.amendments.extend(parse_notes(t))
        else:
            lm = LETTER_PARA_RE.match(strip_notes(t))
            cur = new_para(len(paras) + 1, t, False, label=lm.group("l") if lm else None)
        if cur is not None and cur.clauses and (cm or sm):
            cur.amendments.extend(parse_notes(t))
    # In laws whose paragraphs are lettered ("a.", "b."), unlabeled paragraphs continue the
    # preceding lettered one and are cited by its letter.
    if any(p.label for p in paras):
        last: str | None = None
        for p in paras:
            if p.label:
                last = p.label
            elif last:
                p.label = last
    return paras, numbered


def _validity(
    article_notes: list[AmendmentNote], paras: list[Paragraph]
) -> tuple[date | None, bool, date | None]:
    """(valid_from, repealed, valid_to) derived from amendment notes."""
    repealed_note = next((n for n in article_notes if n.kind in ("mulga", "iptal")), None)
    all_dates = [n.note_date for n in article_notes if n.note_date and n.kind in ("degisik", "ek")]
    for p in paras:
        all_dates += [
            n.note_date
            for n in p.amendments
            if n.note_date and n.kind in ("degisik", "ek", "mulga")
        ]
    valid_from = max(all_dates) if all_dates else None
    return valid_from, repealed_note is not None, repealed_note.note_date if repealed_note else None


def parse_articles(units: list[Unit], document_id: str) -> tuple[list[Article], list[str]]:
    """Parse units into articles. Returns (articles, warnings)."""
    warnings: list[str] = []
    drafts, _preamble = _split_articles(units)
    articles: list[Article] = []
    seen: dict[str, int] = {}
    for d in drafts:
        paras, _numbered = _build_paragraphs(d.first, d.body)
        head = d.first.text
        head_notes = []
        # Notes that precede the first paragraph marker belong to the article itself.
        lead = re.match(r"^((?:\s*\([^()]*(?:\([^()]*\)[^()]*)*\))+)", head)
        if lead:
            head_notes = parse_notes(lead.group(1))
        body_text = "\n".join(p.text for p in paras)
        only_notes = not strip_notes(body_text).strip()
        repealed_by_head = (
            bool(head_notes)
            and only_notes
            and any(n.kind in ("mulga", "iptal") for n in head_notes)
        )
        valid_from, repealed, valid_to = _validity(head_notes, paras)
        repealed = repealed_by_head or (repealed and only_notes)
        if not repealed:
            valid_to = None
        n = d.number
        seen[n] = seen.get(n, 0) + 1
        aid = f"{document_id}:md{n}" + (f"~{seen[n]}" if seen[n] > 1 else "")
        if seen[n] > 1:
            warnings.append(f"madde {n} birden fazla kez geçiyor")
        pages = [u.page for u in [d.first, *d.body] if u.page]
        articles.append(
            Article(
                id=aid,
                document_id=document_id,
                section=d.section,
                number=n,
                title=d.title,
                text=body_text,
                paragraphs=paras,
                amendments=head_notes,
                repealed=repealed,
                valid_from=valid_from,
                valid_to=valid_to,
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                bbox=list(d.first.bbox) if d.first.bbox else None,
            )
        )
    return articles, warnings


def fallback_sections(units: list[Unit], document_id: str, max_chars: int = 1500) -> list[Article]:
    """For documents without articles (SSS, tables, announcements): group units under
    short heading-like lines into pseudo-articles numbered ``B1``, ``B2``..."""
    out: list[Article] = []
    title: str | None = None
    buf: list[Unit] = []

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        text = "\n".join(u.text for u in buf)
        k = len(out) + 1
        pages = [u.page for u in buf if u.page]
        out.append(
            Article(
                id=f"{document_id}:mdB{k}",
                document_id=document_id,
                number=f"B{k}",
                title=title,
                text=text,
                paragraphs=[
                    Paragraph(number=i + 1, text=u.text, explicit=False) for i, u in enumerate(buf)
                ],
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                bbox=list(buf[0].bbox) if buf[0].bbox else None,
            )
        )
        buf = []

    for u in units:
        if (u.bold or u.text.endswith("?")) and _is_title_candidate(u) and len(u.text) < 200:
            flush()
            title = u.text
            continue
        buf.append(u)
        if sum(len(x.text) for x in buf) > max_chars:
            flush()
    flush()
    return out


# --------------------------------------------------------------------------- item style
# YÖK "ilkeler / esaslar" documents: lettered sections ("A. Genel İlkeler", "B- Başvuracak
# Adaylar:") containing numbered items ("1.", "2)"), which play the role of articles.
ITEM_SECTION_RE = re.compile(r"^(?P<l>[A-ZÇĞİÖŞÜ])\s*[.\-–)]\s*(?P<title>\S.{0,150})$")
ITEM_RE = re.compile(r"^(?P<n>\d{1,2})\s*[.)]\s*(?P<rest>\S.*)$", re.S)


def parse_items(units: list[Unit], document_id: str) -> list[Article]:
    """Parse item-numbered documents into pseudo-articles numbered '3' or 'A-3'."""
    letter: str | None = None
    section_title: str | None = None
    subheading: str | None = None
    drafts: list[tuple[str, str | None, str | None, Unit, list[Unit]]] = []
    expected = 1
    for u in units:
        t = u.text.strip()
        if any(m in fold(t) for m in END_MARKERS):
            break
        sm = ITEM_SECTION_RE.match(t)
        if sm and (u.bold or t.isupper() or len(t) < 80) and not ITEM_RE.match(t):
            letter, section_title, subheading, expected = sm.group("l"), t, None, 1
            continue
        im = ITEM_RE.match(t)
        if im:
            n = int(im.group("n"))
            # Accept the expected next number, or a restart at 1 under a new sub-heading.
            if n == expected or (n == 1 and drafts) or (n == expected + 1):
                number = f"{letter}-{n}" if letter else str(n)
                if subheading and letter is None:
                    number = f"{slug_letter(subheading)}-{n}"
                drafts.append(
                    (
                        number,
                        subheading or section_title,
                        section_title,
                        Unit(im.group("rest"), u.page, u.bbox),
                        [],
                    )
                )
                expected = n + 1
                continue
        if drafts and u.bold and _is_title_candidate(u) and len(t) < 100:
            subheading, expected = t, 1
            continue
        if drafts:
            drafts[-1][4].append(u)
    articles: list[Article] = []
    seen: dict[str, int] = {}
    for number, title, section, first, body in drafts:
        paras, _ = _build_paragraphs(first, body)
        seen[number] = seen.get(number, 0) + 1
        aid = f"{document_id}:md{number}" + (f"~{seen[number]}" if seen[number] > 1 else "")
        pages = [x.page for x in [first, *body] if x.page]
        articles.append(
            Article(
                id=aid,
                document_id=document_id,
                section=section,
                number=number,
                title=title,
                text="\n".join(p.text for p in paras),
                paragraphs=paras,
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                bbox=list(first.bbox) if first.bbox else None,
            )
        )
    return articles


def slug_letter(heading: str) -> str:
    """Short prefix from a sub-heading ('Doktora Programı' -> 'DP')."""
    letters = "".join(w[0] for w in heading.split() if w[:1].isalpha())
    return letters.upper()[:3] or "S"
