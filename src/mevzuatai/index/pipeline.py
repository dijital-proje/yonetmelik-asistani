"""M4 indexing: parsed docs -> chunks -> dense + sparse vectors -> Qdrant."""

from __future__ import annotations

import json
import logging
import time
from datetime import date
from pathlib import Path
from typing import Any

from mevzuatai.core.config import Settings
from mevzuatai.core.models import Chunk, ParsedDocument
from mevzuatai.core.text import slugify
from mevzuatai.index.chunking import chunk_document
from mevzuatai.index.models import SentenceTransformerEmbedder
from mevzuatai.index.qdrant_store import QdrantVectorStore
from mevzuatai.index.sparse import BM25SparseEncoder
from mevzuatai.parse.pipeline import load_parsed

log = logging.getLogger(__name__)


def collection_name(strategy: str, embedder: str) -> str:
    return f"mevzuat_{strategy}_{slugify(embedder.split('/')[-1], 30)}"


def date_int(d: date | None) -> int | None:
    return int(d.strftime("%Y%m%d")) if d else None


def chunk_payload(c: Chunk, doc: ParsedDocument, repealed: bool) -> dict[str, Any]:
    d = doc.document
    return {
        "article_id": c.article_id,
        "document_id": c.document_id,
        "paragraph": c.paragraph,
        "strategy": c.strategy,
        "layer": c.layer,
        "institution": c.institution,
        "doc_type": c.doc_type.value,
        "student_levels": c.student_levels,
        "valid_from": date_int(c.valid_from),
        "valid_to": date_int(c.valid_to),
        "doc_effective": date_int(d.effective_date),
        "repealed": repealed,
        "short_name": d.short_name,
        "text": c.text,
    }


def meta_path(settings: Settings, collection: str) -> Path:
    return settings.data_dir / "index" / f"{collection}.json"


def build_index(
    settings: Settings,
    strategy: str = "article",
    embedder_name: str | None = None,
    docs: list[ParsedDocument] | None = None,
) -> dict[str, Any]:
    embedder_name = embedder_name or settings.embedding_model
    docs = docs if docs is not None else load_parsed(settings)
    repealed = {a.id: a.repealed for d in docs for a in d.articles}
    by_doc = {d.document.id: d for d in docs}
    chunks = [c for d in docs for c in chunk_document(d, strategy)]
    texts = [c.text for c in chunks]
    t0 = time.time()
    sparse = BM25SparseEncoder().fit(texts)
    sparse_vecs = sparse.encode_documents(texts)
    embedder = SentenceTransformerEmbedder(embedder_name, settings.device)
    dense_vecs = embedder.embed_documents(texts)
    coll = collection_name(strategy, embedder_name)
    store = QdrantVectorStore(settings.qdrant_url)
    store.recreate(coll, embedder.dim)
    store.upsert(
        coll,
        [c.id for c in chunks],
        dense_vecs,
        sparse_vecs,
        [
            chunk_payload(c, by_doc[c.document_id], repealed.get(c.article_id or "", False))
            for c in chunks
        ],
    )
    meta = {
        "collection": coll,
        "strategy": strategy,
        "embedder": embedder_name,
        "dim": embedder.dim,
        "chunks": len(chunks),
        "documents": len(docs),
        "sparse": {"name": sparse.name, "k1": sparse.k1, "b": sparse.b, "avgdl": sparse.avgdl},
        "seconds": round(time.time() - t0, 1),
    }
    p = meta_path(settings, coll)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("%s: %d parça indekslendi (%.0f sn)", coll, len(chunks), meta["seconds"])
    return meta
