"""FastAPI application: student Q&A, legislation browser, feedback (admin routes in admin.py)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from mevzuatai import __version__
from mevzuatai.analytics.logging import log_query
from mevzuatai.api.services import Services, get_services
from mevzuatai.core.models import NORM_RANK, UNIVERSITY_LAYER, DocType

app = FastAPI(title="MevzuatAI API", version=__version__)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    entry_year: int | None = Field(default=None, ge=1981, le=2100)
    level: str | None = Field(default=None, pattern="^(onlisans|lisans|lisansustu)$")
    layers: list[int] | None = None
    institutions: list[str] | None = None
    university: str | None = Field(default=None, max_length=200)


def _filters(req: AskRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    filters: dict[str, Any] = {}
    if req.layers:
        filters["layers"] = req.layers
    if req.institutions:
        filters["institutions"] = req.institutions
    if req.university:
        filters["university"] = req.university
    profile = {"entry_year": req.entry_year, "level": req.level}
    return filters, profile


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/config")
def config(svc: Services = Depends(get_services)) -> dict[str, Any]:
    llm = svc.settings.llm_provider
    return {
        "disclaimer": svc.app_cfg.get("disclaimer"),
        "llm_provider": llm,
        "llm_model": svc.settings.anthropic_model if llm == "anthropic" else svc.settings.llm_model,
        "external_llm": llm != "ollama",
        "universities": sorted(
            {
                d.document.institution
                for d in svc.registry.documents.values()
                if d.document.layer >= UNIVERSITY_LAYER
                and d.document.id not in svc.registry.unpublished
            }
        ),
    }


@app.post("/api/ask")
def ask(req: AskRequest, svc: Services = Depends(get_services)) -> dict[str, Any]:
    filters, profile = _filters(req)
    t0 = time.time()
    ans = svc.answer_service.answer(req.question, filters, profile)
    out = ans.to_dict()
    out["query_id"] = log_query(
        svc, req.question, filters | profile, ans, int((time.time() - t0) * 1000)
    )
    return out


@app.post("/api/ask/stream")
def ask_stream(req: AskRequest, svc: Services = Depends(get_services)) -> StreamingResponse:
    """Server-sent events: `sources`, `token` (unverified draft), `final` (verified answer)."""
    filters, profile = _filters(req)

    def gen() -> Iterator[str]:
        t0 = time.time()
        for ev in svc.answer_service.stream(req.question, filters, profile):
            if ev["type"] == "final":
                a = ev["answer"]
                a["query_id"] = log_query(
                    svc, req.question, filters | profile, a, int((time.time() - t0) * 1000)
                )
            yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


# ----------------------------------------------------------------------- browser
@app.get("/api/documents")
def documents(svc: Services = Depends(get_services)) -> list[dict[str, Any]]:
    out = []
    for d in svc.registry.documents.values():
        doc = d.document
        out.append(
            {
                "id": doc.id,
                "title": doc.title,
                "short_name": doc.short_name,
                "doc_type": doc.doc_type.value,
                "layer": doc.layer,
                "institution": doc.institution,
                "rg_date": doc.rg_date.isoformat() if doc.rg_date else None,
                "effective_date": doc.effective_date.isoformat() if doc.effective_date else None,
                "articles": len(d.articles),
                "versions": len(doc.versions),
                "has_pdf": any(v.raw_path.endswith(".pdf") for v in doc.versions),
                "published": doc.id not in svc.registry.unpublished,
                "source_url": doc.source_url,
            }
        )
    return sorted(out, key=lambda x: (x["layer"], NORM_RANK[DocType(x["doc_type"])], x["title"]))


@app.get("/api/documents/{doc_id}")
def document(doc_id: str, svc: Services = Depends(get_services)) -> dict[str, Any]:
    d = svc.registry.documents.get(doc_id)
    if d is None:
        raise HTTPException(404, "Belge bulunamadı")
    from mevzuatai.graph.pipeline import load_graph

    graph = load_graph(svc.settings)

    def label(aid: str | None) -> str | None:
        hit = svc.registry.articles.get(aid or "")
        return f"{hit[0].short_name}, md. {hit[1].display_number}" if hit else None

    arts = []
    for a in d.articles:
        out_edges = [
            {
                "target": e.target,
                "type": e.edge_type.value,
                "hint": label(e.target) or e.target_hint,
            }
            for e in graph.neighbors(a.id)
            if e.edge_type.value in ("atif_yapar", "dayanagidir")
        ]
        in_edges = [
            {"source": e.source, "type": e.edge_type.value, "hint": label(e.source)}
            for e in graph.neighbors(a.id, direction="in")
            if e.edge_type.value in ("atif_yapar", "dayanagidir")
        ]
        changes = [
            {"by": e.source, "type": e.edge_type.value, "date": e.target_hint}
            for e in graph.neighbors(a.id, direction="in")
            if e.edge_type.value in ("degistirir", "yururlukten_kaldirir")
        ]
        arts.append(
            {
                **a.model_dump(mode="json", exclude={"paragraphs"}),
                "display_number": a.display_number,
                "paragraphs": [p.model_dump(mode="json") for p in a.paragraphs],
                "cites": out_edges,
                "cited_by": in_edges,
                "changes": changes,
            }
        )
    return {"document": d.document.model_dump(mode="json"), "articles": arts}


@app.get("/api/articles/{article_id}")
def article(article_id: str, svc: Services = Depends(get_services)) -> dict[str, Any]:
    hit = svc.registry.articles.get(article_id)
    if hit is None:
        raise HTTPException(404, "Madde bulunamadı")
    doc, a = hit
    return {
        "document": {
            "id": doc.id,
            "title": doc.title,
            "short_name": doc.short_name,
            "layer": doc.layer,
        },
        "article": {**a.model_dump(mode="json"), "display_number": a.display_number},
    }


def _version_path(svc: Services, doc_id: str, version: int | None, suffix: str) -> Path:
    d = svc.registry.documents.get(doc_id)
    if d is None:
        raise HTTPException(404, "Belge bulunamadı")
    versions = sorted(d.document.versions, key=lambda v: v.version)
    if not versions:
        raise HTTPException(404, "Belgenin dosyası yok")
    v = (
        next((x for x in versions if x.version == version), versions[-1])
        if version
        else versions[-1]
    )
    p = Path(v.raw_path)
    p = p if p.suffix == suffix else p.with_suffix(suffix)
    if not p.exists():
        raise HTTPException(404, f"Bu belge için {suffix} dosyası yok")
    return p


@app.get("/api/documents/{doc_id}/pdf")
def document_pdf(
    doc_id: str, version: int | None = None, svc: Services = Depends(get_services)
) -> FileResponse:
    return FileResponse(_version_path(svc, doc_id, version, ".pdf"), media_type="application/pdf")


@app.get("/api/documents/{doc_id}/html")
def document_html(
    doc_id: str, version: int | None = None, svc: Services = Depends(get_services)
) -> Response:
    p = _version_path(svc, doc_id, version, ".html")
    return Response(p.read_bytes(), media_type="text/html; charset=utf-8")


@app.get("/api/documents/{doc_id}/diff")
def document_diff(
    doc_id: str, a: int, b: int, svc: Services = Depends(get_services)
) -> dict[str, Any]:
    from mevzuatai.feedback.versions import diff_versions

    return diff_versions(svc, doc_id, a, b)


from mevzuatai.api import admin, feedback  # noqa: E402

app.include_router(feedback.router)
app.include_router(admin.router)
