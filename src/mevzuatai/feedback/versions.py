"""Compare two downloaded versions of a document article by article."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from mevzuatai.core.models import ManifestEntry
from mevzuatai.parse.pipeline import parse_entry

if TYPE_CHECKING:
    from mevzuatai.api.services import Services


def _articles_for_version(svc: Services, doc_id: str, version: int) -> dict[str, str]:
    d = svc.registry.documents.get(doc_id)
    if d is None:
        raise HTTPException(404, "Belge bulunamadı")
    v = next((x for x in d.document.versions if x.version == version), None)
    if v is None:
        raise HTTPException(404, f"Sürüm {version} yok")
    raw = Path(v.raw_path)
    meta: dict[str, str] = {}
    if raw.with_suffix(".html").exists() and raw.suffix == ".pdf":
        meta["html_path"] = str(raw.with_suffix(".html"))
    entry = ManifestEntry(
        id=doc_id, title=d.document.title, url=d.document.source_url or "", doc_type=d.document.doc_type,
        layer=d.document.layer, institution=d.document.institution, status="ok", raw_path=str(raw),
        sha256=v.sha256, version=v.version, meta=meta,
    )  # fmt: skip
    parsed, _ = parse_entry(entry)
    return {a.number: a.text for a in parsed.articles}


def diff_versions(svc: Services, doc_id: str, a: int, b: int) -> dict[str, Any]:
    old, new = _articles_for_version(svc, doc_id, a), _articles_for_version(svc, doc_id, b)
    changes = []
    for num in list(dict.fromkeys([*old, *new])):
        o, n = old.get(num), new.get(num)
        if o == n:
            continue
        status = "eklendi" if o is None else "kaldırıldı" if n is None else "değişti"
        diff = list(
            difflib.unified_diff((o or "").splitlines(), (n or "").splitlines(), lineterm="", n=1)
        )[2:]
        changes.append({"number": num, "status": status, "diff": diff})
    return {"document_id": doc_id, "from": a, "to": b, "changes": changes}
