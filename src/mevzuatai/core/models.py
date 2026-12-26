"""Core data model shared by every pipeline stage."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class DocType(StrEnum):
    KANUN = "kanun"
    CB_KARARI = "cb_karari"
    YONETMELIK = "yonetmelik"
    YONERGE = "yonerge"
    USUL_ESAS = "usul_esas"
    SSS = "sss"
    DUYURU = "duyuru"


# Norm hierarchy layer per document type (1 = highest).
LAYER_BY_TYPE: dict[DocType, int] = {
    DocType.KANUN: 1,
    DocType.CB_KARARI: 1,
    DocType.YONETMELIK: 2,
    DocType.USUL_ESAS: 2,
    DocType.YONERGE: 3,
    DocType.SSS: 4,
    DocType.DUYURU: 4,
}

# Finer-grained precedence used for conflict resolution (lower wins).
NORM_RANK: dict[DocType, int] = {
    DocType.KANUN: 0,
    DocType.CB_KARARI: 1,
    DocType.YONETMELIK: 2,
    DocType.USUL_ESAS: 3,
    DocType.YONERGE: 4,
    DocType.SSS: 5,
    DocType.DUYURU: 6,
}
UNIVERSITY_LAYER = 3  # layers from here on (3 university, 4 faculty) belong to one university


class AmendmentNote(BaseModel):
    """An inline note such as '(Değişik: 2/7/2012-6353/59 md.)'."""

    kind: str  # degisik | mulga | ek | iptal
    raw: str
    note_date: date | None = None
    reference: str | None = None  # e.g. "RG-12/4/2022-31807" or "6353/59 md."


class SubClause(BaseModel):
    """Alt bent: '1)', '2)' ..."""

    label: str
    text: str


class Clause(BaseModel):
    """Bent: 'a)', 'b)' ..."""

    label: str
    text: str
    sub_clauses: list[SubClause] = Field(default_factory=list)


class Paragraph(BaseModel):
    """Fıkra: '(1)', '(2)' ... Laws without numbered paragraphs get implicit numbers."""

    number: int
    text: str
    clauses: list[Clause] = Field(default_factory=list)
    label: str | None = None  # letter label in laws citing "(c) fıkrası" (2547 md. 44)
    explicit: bool = True  # False when number was inferred from line breaks
    amendments: list[AmendmentNote] = Field(default_factory=list)


def display_article_number(number: str) -> str:
    """'G1' -> 'Geçici 1', 'E3' -> 'Ek 3', 'X2880-G1' -> '2880 s. Kanun geçici 1',
    'A-3' -> 'A-3' (item-numbered documents), 'B2' -> 'Bölüm 2' (unstructured)."""
    import re

    if m := re.fullmatch(r"X(\w+)-(.+)", number):
        return f"{m.group(1)} s. Kanun {display_article_number(m.group(2)).lower()}"
    if m := re.fullmatch(r"G0\.(\d+)", number):
        return f"Numarasız geçici ({m.group(1)})"
    if re.fullmatch(r"G\d.*", number):
        return f"Geçici {number[1:]}"
    if re.fullmatch(r"E\d.*", number):
        return f"Ek {number[1:]}"
    if re.fullmatch(r"B\d+", number):
        return f"Bölüm {number[1:]}"
    return number


class Article(BaseModel):
    id: str  # "<document_id>:md<no>"
    document_id: str
    section: str | None = None  # "BİRİNCİ BÖLÜM – Amaç, Kapsam ..."
    number: str  # "5", "G1" (geçici), "E3" (ek), "5/A"
    title: str | None = None
    text: str
    paragraphs: list[Paragraph] = Field(default_factory=list)
    amendments: list[AmendmentNote] = Field(default_factory=list)
    repealed: bool = False
    valid_from: date | None = None
    valid_to: date | None = None
    page_start: int | None = None  # 1-based PDF page
    page_end: int | None = None
    bbox: list[float] | None = None  # [x0, y0, x1, y1] on page_start, PDF points

    @property
    def display_number(self) -> str:
        return display_article_number(self.number)


class DocumentVersion(BaseModel):
    version: int
    sha256: str
    downloaded_at: datetime
    raw_path: str


class Document(BaseModel):
    id: str
    title: str
    short_name: str | None = None
    doc_type: DocType
    layer: int
    institution: str
    source_url: str | None = None
    rg_date: date | None = None  # Resmî Gazete tarihi
    rg_number: str | None = None
    law_number: str | None = None  # "2547"
    accepted_date: date | None = None
    effective_date: date | None = None
    repealed: bool = False
    versions: list[DocumentVersion] = Field(default_factory=list)
    sha256: str | None = None
    downloaded_at: datetime | None = None
    student_levels: list[str] = Field(default_factory=list)  # onlisans, lisans, lisansustu
    ocr_used: bool = False
    ocr_quality: float | None = None
    parse_warnings: list[str] = Field(default_factory=list)


class ParsedDocument(BaseModel):
    document: Document
    articles: list[Article]


class Chunk(BaseModel):
    id: str
    document_id: str
    article_id: str | None
    paragraph: int | None = None
    text: str
    strategy: str  # fixed | paragraph | article
    layer: int
    institution: str
    doc_type: DocType
    valid_from: date | None = None
    valid_to: date | None = None
    student_levels: list[str] = Field(default_factory=list)


class EdgeType(StrEnum):
    ATIF_YAPAR = "atif_yapar"
    DEGISTIRIR = "degistirir"
    YURURLUKTEN_KALDIRIR = "yururlukten_kaldirir"
    DAYANAGIDIR = "dayanagidir"
    CELISIR = "celisir"


class Edge(BaseModel):
    source: str  # article id
    target: str | None  # article or document id; None when unresolved
    edge_type: EdgeType
    method: str  # regex | llm | manual
    confidence: float
    raw: str  # matched citation text
    target_hint: str | None = None  # human-readable target when unresolved


class ManifestEntry(BaseModel):
    id: str
    title: str
    url: str
    doc_type: DocType
    layer: int
    institution: str
    status: str  # ok | failed | skipped | manual
    reason: str | None = None
    sha256: str | None = None
    downloaded_at: datetime | None = None
    raw_path: str | None = None
    content_type: str | None = None
    version: int = 0
    source: str = "crawler"  # crawler | inbox
    meta: dict[str, str] = Field(default_factory=dict)
    history: list[dict[str, str]] = Field(default_factory=list)  # previous versions
