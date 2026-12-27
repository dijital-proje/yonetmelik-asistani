"""Chunking strategies (AR-1): fixed | paragraph | article (default)."""

from __future__ import annotations

from collections.abc import Iterator

from mevzuatai.core.models import UNIVERSITY_LAYER, Article, Chunk, ParsedDocument
from mevzuatai.parse.structure import strip_notes

STRATEGIES = ("fixed", "paragraph", "article")

ARTICLE_MAX_WORDS = 380  # ~512 tokens for Turkish with a multilingual tokenizer
FIXED_WORDS = 200
FIXED_OVERLAP = 40


def header(doc: ParsedDocument, a: Article) -> str:
    d = doc.document
    title = f" – {a.title}" if a.title else ""
    return f"{d.short_name or d.title}, md. {a.display_number}{title}"


def _base(doc: ParsedDocument, a: Article | None) -> dict:
    d = doc.document
    return {
        "document_id": d.id,
        "layer": d.layer,
        "institution": d.institution,
        "doc_type": d.doc_type,
        "student_levels": d.student_levels,
        "valid_from": a.valid_from if a else d.effective_date,
        "valid_to": a.valid_to if a else None,
    }


def _clean(text: str) -> str:
    # Amendment notes add noise to embeddings; they stay in the stored article text.
    return strip_notes(text)


def article_chunks(doc: ParsedDocument) -> Iterator[Chunk]:
    """One chunk per article; long articles are split into groups of consecutive paragraphs."""
    for a in doc.articles:
        if a.repealed and not _clean(a.text):
            continue
        head = header(doc, a)
        body = _clean(a.text)
        if len(body.split()) <= ARTICLE_MAX_WORDS or len(a.paragraphs) <= 1:
            yield Chunk(
                id=f"{a.id}#a",
                article_id=a.id,
                text=f"{head}\n{body}",
                strategy="article",
                **_base(doc, a),
            )
            continue
        group: list[str] = []
        first_par: int | None = None
        part = 0
        for p in a.paragraphs:
            ptxt = _clean(p.text)
            if group and len(" ".join(group).split()) + len(ptxt.split()) > ARTICLE_MAX_WORDS:
                part += 1
                yield Chunk(
                    id=f"{a.id}#a{part}", article_id=a.id, paragraph=first_par,
                    text=f"{head}\n" + "\n".join(group), strategy="article", **_base(doc, a),
                )  # fmt: skip
                group, first_par = [], None
            group.append(ptxt)
            first_par = first_par or p.number
        if group:
            part += 1
            yield Chunk(
                id=f"{a.id}#a{part}", article_id=a.id, paragraph=first_par,
                text=f"{head}\n" + "\n".join(group), strategy="article", **_base(doc, a),
            )  # fmt: skip


def paragraph_chunks(doc: ParsedDocument) -> Iterator[Chunk]:
    """One chunk per paragraph (fıkra), prefixed with the article header for context."""
    for a in doc.articles:
        head = header(doc, a)
        for p in a.paragraphs:
            txt = _clean(p.text)
            if not txt:
                continue
            yield Chunk(
                id=f"{a.id}#p{p.number}", article_id=a.id, paragraph=p.number,
                text=f"{head}\n{txt}", strategy="paragraph", **_base(doc, a),
            )  # fmt: skip


def article_and_paragraph_chunks(doc: ParsedDocument) -> Iterator[Chunk]:
    """University regulations pack several student rules into one article (e.g. art. 25: number,
    weight and absence rules of midterms). Indexing the paragraphs as well lets the reranker see
    the one rule that was asked about instead of the diluted article."""
    yield from article_chunks(doc)
    several = {a.id for a in doc.articles if len(a.paragraphs) > 1}
    for c in paragraph_chunks(doc):
        if c.article_id in several:
            yield c


def fixed_chunks(doc: ParsedDocument) -> Iterator[Chunk]:
    """Fixed-size word windows over the whole document, ignoring structure (baseline).
    Each chunk is attributed to the article in which it starts."""
    words: list[tuple[str, str]] = []  # (word, article_id)
    for a in doc.articles:
        for w in _clean(a.text).split():
            words.append((w, a.id))
    arts = {a.id: a for a in doc.articles}
    step = FIXED_WORDS - FIXED_OVERLAP
    for k, i in enumerate(range(0, max(len(words) - FIXED_OVERLAP, 1), step)):
        window = words[i : i + FIXED_WORDS]
        if not window:
            break
        aid = window[0][1]
        yield Chunk(
            id=f"{doc.document.id}#f{k}", article_id=aid, text=" ".join(w for w, _ in window),
            strategy="fixed", **_base(doc, arts[aid]),
        )  # fmt: skip


def chunk_document(doc: ParsedDocument, strategy: str = "article") -> list[Chunk]:
    if strategy == "article" and doc.document.layer >= UNIVERSITY_LAYER:
        return list(article_and_paragraph_chunks(doc))
    fn = {"article": article_chunks, "paragraph": paragraph_chunks, "fixed": fixed_chunks}[strategy]
    return list(fn(doc))
