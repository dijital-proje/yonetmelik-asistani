"""Citation extraction and resolution for Turkish legislation (regex based).

Handles, e.g.:
- "2547 sayılı Kanunun 44 üncü maddesinin (c) fıkrası"
- "4/11/1981 tarihli ve 2547 sayılı Yükseköğretim Kanununun 5 inci maddesine göre"
- "bu Yönetmeliğin 12 nci maddesi", "bu Kanunun ek 3 üncü maddesi", "geçici 2 nci madde"
- "aynı Kanunun 46 ncı maddesi"
- "Lisansüstü Eğitim ve Öğretim Yönetmeliğinin 9 uncu maddesi" (by title)
- "Dayanak" articles  -> dayanagidir
- "(Değişik: 13/2/2011-6111/171 md.)", "(Mülga:RG-10/6/2020-31151)" -> degistirir / yururlukten_kaldirir
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mevzuatai.core.models import Article, Edge, EdgeType, ParsedDocument
from mevzuatai.core.text import fold

_ORD = r"(?:\s*['’]?\s*(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü|ci|cı|cu|cü|ı|i|u|ü|\.))"
_ART_NO = rf"(?:(?P<kind>ek|geçici|ek geçici)\s+)?(?P<no>\d{{1,3}})(?:\s*/\s*(?P<suf>[A-ZÇĞİÖŞÜ]))?{_ORD}?"
_ART_WORD = r"madde(?:si|sinin|sine|sinde|sinden|nin|ye|de|den|ler|lerinin|lerine|lerinde)?"
_PART = (
    r"(?:\s+(?:(?P<fikra_ord>birinci|ikinci|üçüncü|dördüncü|beşinci|altıncı|yedinci|sekizinci|dokuzuncu|onuncu|son)"
    r"|\(\s*(?P<part>[a-zçğıöşü0-9]{1,2})\s*\)|(?P<part2>\d{1,2})\s*(?:inci|nci|üncü|uncu|ncı|ıncı))"
    r"\s+(?P<part_kind>fıkra|ben[dt]|alt ben[dt]|paragraf)\w*)?"
)
ARTICLE_REF = re.compile(rf"\b{_ART_NO}\s+{_ART_WORD}\b{_PART}", re.I)
LAW_REF = re.compile(
    r"(?:(?P<date>\d{1,2}/\d{1,2}/\d{4})\s+tarihli\s+(?:ve\s+)?)?(?P<law>\d{3,4})\s+sayılı\s+"
    r"(?P<name>(?:[A-ZÇĞİÖŞÜ][\wçğıöşüÇĞİÖŞÜâîû’']*\s+){0,12}?)"
    r"(?P<kw>Kanun(?:\s+Hükmünde\s+Kararname)?|KHK|Cumhurbaşkanlığı\s+Kararnamesi)\w*",
)
SELF_REF = re.compile(
    r"\b(?P<scope>bu|aynı|anılan|söz konusu)\s+(?P<kw>Kanun|Yönetmeli[kğ]|Usul ve Esaslar|Esaslar|Yönerge|Karar|İlkeler)\w*",
    re.I,
)
AMEND_NOTE = re.compile(r"\((?P<kind>Değişik|Ek|Mülga|İptal)[^:()]*:\s*(?P<body>[^()]*)\)", re.I)
_LAW_ARTICLE_IN_NOTE = re.compile(r"(?:KHK\s*-\s*)?(?P<law>\d{3,4})\s*/\s*(?P<art>\d{1,3})\s*md")
_RG_IN_NOTE = re.compile(r"RG\s*-\s*(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})\s*-\s*(?P<no>\d+)")

_FIKRA_ORD = {
    "birinci": "1", "ikinci": "2", "üçüncü": "3", "dördüncü": "4", "beşinci": "5",
    "altıncı": "6", "yedinci": "7", "sekizinci": "8", "dokuzuncu": "9", "onuncu": "10",
}  # fmt: skip


@dataclass
class Citation:
    source: str
    raw: str
    start: int
    target_doc: str | None
    target_article: str | None  # article number ("44", "E3", "G2")
    detail: str | None  # "f.1", "b.c" ...
    hint: str


def _article_number(kind: str | None, no: str, suf: str | None) -> str:
    k = fold(kind or "")
    prefix = "G" if "gecici" in k else "E" if k.startswith("ek") else ""
    return f"{prefix}{no}" + (f"/{suf.upper()}" if suf else "")


def _detail(m: re.Match[str]) -> str | None:
    if not m.group("part_kind"):
        return None
    pk = fold(m.group("part_kind"))
    tag = "f" if pk.startswith("fikra") else "p" if pk.startswith("paragraf") else "b"
    val = (
        m.group("part") or m.group("part2") or _FIKRA_ORD.get((m.group("fikra_ord") or "").lower())
    )
    if (m.group("fikra_ord") or "").lower() == "son":
        val = "son"
    return f"{tag}.{val}" if val else None


class DocumentIndex:
    """Lookup tables for resolving citation targets."""

    def __init__(self, docs: list[ParsedDocument]) -> None:
        self.by_law: dict[str, ParsedDocument] = {}
        self.by_title: list[tuple[str, ParsedDocument]] = []
        self.articles: dict[str, dict[str, Article]] = {}
        for d in docs:
            if d.document.law_number:
                self.by_law[d.document.law_number] = d
            self.by_title.append((fold(d.document.title), d))
            self.articles[d.document.id] = {}
            for a in d.articles:
                self.articles[d.document.id].setdefault(a.number, a)
        # Longest titles first so that "X Yönetmeliği" does not match a shorter prefix title.
        self.by_title.sort(key=lambda x: -len(x[0]))

    def article_id(self, doc_id: str, number: str) -> str | None:
        a = self.articles.get(doc_id, {}).get(number)
        return a.id if a else None

    def find_title_before(self, prefix: str) -> ParsedDocument | None:
        """A document whose title ends right at the end of `prefix` (genitive allowed)."""
        window = fold(prefix[-220:])
        for title, d in self.by_title:
            # Genitive suffixes: "...Yönetmeliğinin", "...Esasların", "...Kanununun"
            stem = re.sub(
                r"(yonetmeligi|yonetmelik|esaslar|ilkeler|kanunu|karari)$", "", title
            ).strip()
            if len(stem) < 10:
                continue
            if re.search(
                re.escape(stem) + r"\s*(yonetmelig|yonetmelik|esaslar|ilkeler|kanun|karar)\w*\s*$",
                window,
            ):
                return d
        return None


_LAW_NO_RE = re.compile(r"(?P<law>\d{3,4})\s+sayılı\s", re.I)
_LAW_KW_END = re.compile(
    r"^[^.;:()]{0,200}?(?:Kanun(?:\s+Hükmünde\s+Kararname)?|KHK|Kararname)\w*(?:[’']\w+)?\s*$"
)
_LAW_ADDED_BY = re.compile(
    r"^[^.;:()]{0,160}?Kanun\w*(?:[’']\w+)?\s+(?:\d{3,4}\s+sayılı\s+Kanun\w*\s+)?"
    r"(?:eklenen|değişik|değiştirilen)\s*$"
)
_ENUM_TAIL = re.compile(
    rf"((?:\d{{1,3}}{_ORD}?\s*(?:,\s*|\s*-\s*|\s+ve\s+|\s+ile\s+|\s+veya\s+))+)$", re.I
)
# Text allowed between two chained article references that share the same law:
# "... 7 nci maddesinin birinci fıkrasının (e) bendine ve 44 üncü maddesinin ..."
_CHAIN_GAP = re.compile(
    r"^(?:\s*(?:\(\s*[a-zçğıöşü0-9]{1,2}\s*\)(?:\s*(?:ve|ile|veya|,)\s*\(\s*[a-zçğıöşü0-9]{1,2}\s*\))*"
    r"|\w+)\s*(?:fıkra|ben[dt]|alt\s+ben[dt]|paragraf|cümle)\w*)*[\s,;]*(?:ve|ile|veya|ya\s+da)?[\s,]*$",
    re.I,
)
_KANUN_SELF = ("kanun",)


def _law_before(prefix: str) -> re.Match[str] | None:
    """The nearest 'NNNN sayılı ... Kanun(un)' phrase that ends right at the end of `prefix`."""
    best = None
    for lm in _LAW_NO_RE.finditer(prefix):
        tail = prefix[lm.start() :]
        if _LAW_KW_END.match(tail) or _LAW_ADDED_BY.match(tail):
            best = lm  # later matches are nearer to the article phrase
    return best


_INSTRUMENTAL = re.compile(r"Kanun\w*?(?:la|le)\s*$", re.I)


def _resolve_doc(
    prefix: str, masked_before: str, doc: ParsedDocument, index: DocumentIndex
) -> tuple[str | None, str, int | None]:
    """Decide which document an article reference points to. Returns (doc_id, hint, raw_start)."""
    law = _law_before(prefix)
    if law and _INSTRUMENTAL.search(prefix):
        # "... 4702 sayılı Kanunla 45 inci maddesine eklenen": 4702 is the amending act; the
        # article belongs to the law mentioned before it.
        earlier = [
            x for x in _LAW_NO_RE.finditer(masked_before) if x.group("law") != law.group("law")
        ]
        if earlier:
            law_no = earlier[-1].group("law")
            t = index.by_law.get(law_no)
            return (t.document.id if t else None), f"{law_no} sayılı Kanun", None
    if law:
        law_no = law.group("law")
        t = index.by_law.get(law_no)
        return (t.document.id if t else None), f"{law_no} sayılı Kanun", law.start()
    sm = None
    for s_ in SELF_REF.finditer(prefix):
        if len(prefix) - s_.end() <= 8:
            sm = s_
    if sm:
        scope, kw = fold(sm.group("scope")), fold(sm.group("kw"))
        is_law_kw = kw.startswith("kanun")
        doc_is_law = doc.document.doc_type.value == "kanun"
        if scope == "bu" and (is_law_kw == doc_is_law):
            return doc.document.id, "bu belge", sm.start()
        # "aynı/anılan Kanun", or "bu Kanun" inside a non-law document: the most recent
        # law mentioned earlier in the article (or the document title).
        prev = list(_LAW_NO_RE.finditer(masked_before)) or list(
            _LAW_NO_RE.finditer(doc.document.title)
        )
        if prev:
            law_no = prev[-1].group("law")
            t = index.by_law.get(law_no)
            return (t.document.id if t else None), f"{law_no} sayılı Kanun", sm.start()
        return doc.document.id, "bu belge", sm.start()
    titled = index.find_title_before(prefix)
    if titled is not None:
        return titled.document.id, titled.document.title, None
    if re.search(
        r"(yonetmelig|kanun|esaslar|karar|kararname|yonerge|ilkeler|anayasa)[\w’']*\s*$",
        fold(prefix),
    ):
        return None, f"korpus dışı: …{prefix.strip()[-80:]}", None
    return doc.document.id, "bu belge", None


def extract_citations(doc: ParsedDocument, index: DocumentIndex) -> list[Citation]:
    out: list[Citation] = []
    for a in doc.articles:
        text = a.text
        # Mask amendment notes so their law/article numbers are not read as citations.
        masked = AMEND_NOTE.sub(lambda m: " " * len(m.group(0)), text)
        last: tuple[int, str | None, str, int] | None = None  # (end, doc, hint, raw_from)
        for m in ARTICLE_REF.finditer(masked):
            numbers = [_article_number(m.group("kind"), m.group("no"), m.group("suf"))]
            offset = max(0, m.start() - 250)
            prefix = masked[offset : m.start()]
            # Enumerations: "44 üncü ve 46 ncı maddelerine" -> 44 and 46
            if em := _ENUM_TAIL.search(prefix):
                kind = m.group("kind")
                extra = re.findall(r"\d{1,3}", em.group(1))
                numbers = [_article_number(kind, n, None) for n in extra] + numbers
                prefix = prefix[: em.start()]
            gap_start = offset + len(prefix)
            if last and last[0] <= gap_start and _CHAIN_GAP.match(masked[last[0] : gap_start]):
                target_doc, hint_doc, raw_from = last[1], last[2], last[3]
            else:
                target_doc, hint_doc, raw_start = _resolve_doc(
                    prefix, masked[:gap_start], doc, index
                )
                raw_from = offset + raw_start if raw_start is not None else m.start()
            if a.number.startswith("X") and hint_doc == "bu belge":
                # Provisions of amending laws printed after the main law: "bu Kanun" and
                # bare references point into the amending law, which is not in the corpus.
                target_doc, hint_doc = None, f"değiştiren kanun ({a.display_number}) içi atıf"
            last = (m.end(), target_doc, hint_doc, raw_from)
            for number in numbers:
                if (
                    target_doc == doc.document.id
                    and number == a.number
                    and m.group("part_kind") is None
                ):
                    continue  # "bu madde" style self-reference
                out.append(
                    Citation(
                        source=a.id,
                        raw=text[raw_from : m.end()].strip(),
                        start=m.start(),
                        target_doc=target_doc,
                        target_article=number,
                        detail=_detail(m) if number == numbers[-1] else None,
                        hint=f"{hint_doc} md. {number}",
                    )
                )
    return out


def citation_edges(doc: ParsedDocument, index: DocumentIndex) -> tuple[list[Edge], list[Citation]]:
    """Returns (edges, unresolved citations)."""
    edges: list[Edge] = []
    unresolved: list[Citation] = []
    for c in extract_citations(doc, index):
        target = index.article_id(c.target_doc, c.target_article or "") if c.target_doc else None
        if target is None:
            unresolved.append(c)
        source_art = next(a for a in doc.articles if a.id == c.source)
        is_basis = (source_art.title or "").lower().startswith(
            "dayanak"
        ) and c.target_doc != doc.document.id
        edges.append(
            Edge(
                source=c.source,
                target=target,
                edge_type=EdgeType.DAYANAGIDIR if is_basis else EdgeType.ATIF_YAPAR,
                method="regex",
                confidence=0.95 if target else 0.0,
                raw=c.raw[-300:],
                target_hint=c.hint + (f" ({c.detail})" if c.detail else ""),
            )
        )
    return edges, unresolved


def amendment_edges(doc: ParsedDocument) -> list[Edge]:
    """Edges from inline amendment notes: external amending act -> this article."""
    edges: list[Edge] = []
    for a in doc.articles:
        notes = list(a.amendments) + [n for p in a.paragraphs for n in p.amendments]
        seen: set[tuple[str, str]] = set()
        for n in notes:
            body = n.raw
            src: str | None = None
            if lm := _LAW_ARTICLE_IN_NOTE.search(body):
                src = f"ext:kanun:{lm.group('law')}:md{lm.group('art')}"
            elif rm := _RG_IN_NOTE.search(body):
                src = f"ext:rg:{rm.group('y')}-{int(rm.group('m')):02d}-{int(rm.group('d')):02d}:{rm.group('no')}"
            if not src:
                continue
            etype = (
                EdgeType.YURURLUKTEN_KALDIRIR
                if n.kind in ("mulga", "iptal")
                else EdgeType.DEGISTIRIR
            )
            key = (src, etype.value)
            if key in seen:
                continue
            seen.add(key)
            edges.append(
                Edge(
                    source=src,
                    target=a.id,
                    edge_type=etype,
                    method="regex",
                    confidence=0.99,
                    raw=n.raw,
                    target_hint=n.note_date.isoformat() if n.note_date else None,
                )
            )
    return edges
