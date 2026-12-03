"""Admin panel API (M7/M8): login, dashboards, feedback review, document management."""

from __future__ import annotations

import json
import re
import threading
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel

from mevzuatai.analytics.reports import dashboard
from mevzuatai.api.auth import COOKIE, MAX_AGE, authenticate, make_token, require_admin
from mevzuatai.api.services import Services, get_services
from mevzuatai.core.models import DocType
from mevzuatai.core.text import slugify
from mevzuatai.db import DocumentState, Feedback, QueryLog

router = APIRouter(prefix="/api/admin")
_jobs: dict[str, dict[str, Any]] = {}


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(
    req: LoginRequest, response: Response, svc: Services = Depends(get_services)
) -> dict[str, str]:
    if not authenticate(svc, req.username, req.password):
        raise HTTPException(401, "Kullanıcı adı veya parola hatalı")
    response.set_cookie(
        COOKIE, make_token(svc, req.username), max_age=MAX_AGE, httponly=True, samesite="strict"
    )
    return {"username": req.username}


@router.post("/logout")
def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(COOKIE)
    return {"status": "ok"}


@router.get("/me")
def me(user: str = Depends(require_admin)) -> dict[str, str]:
    return {"username": user}


@router.get("/dashboard")
def get_dashboard(
    days: int = 30, _: str = Depends(require_admin), svc: Services = Depends(get_services)
) -> dict[str, Any]:
    titles = {
        aid: f"{doc.short_name}, md. {a.display_number}" + (f" – {a.title}" if a.title else "")
        for aid, (doc, a) in svc.registry.articles.items()
    }
    with svc.db() as s:
        return dashboard(s, titles, svc.settings.manifest_path, days=days)


# ------------------------------------------------------------------ feedback review (M8)
class Correction(BaseModel):
    corrected_answer: str
    corrected_sources: list[str] = []
    dismiss: bool = False


@router.get("/feedback")
def list_feedback(
    status: str = "open", _: str = Depends(require_admin), svc: Services = Depends(get_services)
) -> list[dict[str, Any]]:
    with svc.db() as s:
        rows = s.query(Feedback, QueryLog).join(QueryLog, Feedback.query_id == QueryLog.id)
        if status != "all":
            rows = rows.filter(Feedback.status == status)
        return [
            {"id": f.id, "rating": f.rating, "wrong_source": f.wrong_source, "comment": f.comment,
             "status": f.status, "question": q.question, "answer": q.answer, "cited": q.cited,
             "created_at": f.created_at.isoformat()}
            for f, q in rows.order_by(Feedback.created_at.desc()).limit(200)
        ]  # fmt: skip


@router.post("/feedback/{fid}")
def review_feedback(
    fid: int, c: Correction, _: str = Depends(require_admin), svc: Services = Depends(get_services)
) -> dict[str, Any]:
    from mevzuatai.feedback.candidates import append_candidate

    with svc.db() as s, s.begin():
        f = s.get(Feedback, fid)
        if f is None:
            raise HTTPException(404, "Geri bildirim yok")
        q = s.get(QueryLog, f.query_id)
        f.reviewed_at = datetime.now(UTC)
        if c.dismiss:
            f.status = "dismissed"
            return {"status": f.status}
        unknown = [a for a in c.corrected_sources if a not in svc.registry.articles]
        if unknown:
            raise HTTPException(400, f"Bilinmeyen madde kimlikleri: {unknown}")
        f.status, f.corrected_answer, f.corrected_sources = (
            "corrected",
            c.corrected_answer,
            c.corrected_sources,
        )
        path = append_candidate(
            svc.settings, q.question if q else "", c.corrected_answer, c.corrected_sources, fid
        )
        return {"status": f.status, "candidate_file": str(path)}


# ------------------------------------------------------------------ documents (M7)
class PublishRequest(BaseModel):
    published: bool
    note: str | None = None


@router.post("/documents/{doc_id}/publish")
def publish(
    doc_id: str,
    req: PublishRequest,
    _: str = Depends(require_admin),
    svc: Services = Depends(get_services),
) -> dict[str, Any]:
    if doc_id not in svc.registry.documents:
        raise HTTPException(404, "Belge bulunamadı")
    with svc.db() as s, s.begin():
        st = s.get(DocumentState, doc_id) or DocumentState(document_id=doc_id)
        st.published, st.note, st.updated_at = req.published, req.note, datetime.now(UTC)
        s.merge(st)
    svc.refresh_publication()
    return {"document_id": doc_id, "published": req.published}


def _run_job(job_id: str, svc: Services, doc_id: str | None) -> None:
    from mevzuatai.graph.pipeline import run_graph
    from mevzuatai.index.pipeline import build_index
    from mevzuatai.ingest.inbox import process_inbox
    from mevzuatai.ingest.manifest import Manifest
    from mevzuatai.parse.pipeline import run_parse

    job = _jobs[job_id]
    try:
        st = svc.settings
        job["step"] = "inbox"
        m = Manifest(st.manifest_path)
        process_inbox(st.data_dir / "inbox", m, st.raw_dir)
        m.save()
        job["step"] = "ayrıştırma"
        run_parse(st, only=doc_id)
        job["step"] = "atıf grafı"
        run_graph(st)
        job["step"] = "indeksleme"
        build_index(st)
        svc.reload()
        job.update(status="done", step="bitti", finished_at=datetime.now(UTC).isoformat())
    except Exception as e:
        job.update(status="failed", error=str(e))


def _start_job(svc: Services, doc_id: str | None) -> dict[str, Any]:
    job_id = datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
    _jobs[job_id] = {"id": job_id, "status": "running", "step": "başladı", "document_id": doc_id}
    threading.Thread(target=_run_job, args=(job_id, svc, doc_id), daemon=True).start()
    return _jobs[job_id]


@router.post("/documents/{doc_id}/reprocess")
def reprocess(
    doc_id: str, _: str = Depends(require_admin), svc: Services = Depends(get_services)
) -> dict[str, Any]:
    if doc_id not in svc.registry.documents:
        raise HTTPException(404, "Belge bulunamadı")
    return _start_job(svc, doc_id)


@router.post("/documents/upload")
async def upload(
    file: UploadFile = File(...),
    title: str = Form(...),
    doc_type: str = Form("yonerge"),
    layer: int = Form(3),
    institution: str = Form("Belirtilmemiş"),
    url: str = Form(""),
    _: str = Depends(require_admin),
    svc: Services = Depends(get_services),
) -> dict[str, Any]:
    name = file.filename or "belge"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ("pdf", "docx", "html", "htm"):
        raise HTTPException(400, "Yalnızca PDF, DOCX veya HTML yüklenebilir")
    DocType(doc_type)  # validate
    data = await file.read()
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(400, "Dosya 50 MB'den büyük")
    stem = slugify(title, 60) or re.sub(r"\W+", "-", name)
    inbox = svc.settings.data_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / f"{stem}.{ext}").write_bytes(data)
    meta = {"title": title, "doc_type": doc_type, "layer": layer, "institution": institution}
    if url:
        meta["url"] = url
    (inbox / f"{stem}.yaml").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return _start_job(svc, f"inbox-{slugify(title, 50)}")


@router.get("/jobs/{job_id}")
def job_status(job_id: str, _: str = Depends(require_admin)) -> dict[str, Any]:
    if job_id not in _jobs:
        raise HTTPException(404, "İş bulunamadı")
    return _jobs[job_id]
