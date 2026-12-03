"""Manually dropped files: data/inbox/*.pdf|docx|html (+ optional <name>.yaml sidecar)."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from mevzuatai.core.models import LAYER_BY_TYPE, DocType, ManifestEntry
from mevzuatai.core.text import slugify
from mevzuatai.ingest.manifest import Manifest

log = logging.getLogger(__name__)

SUPPORTED = {".pdf", ".docx", ".html", ".htm"}


def process_inbox(inbox: Path, manifest: Manifest, raw_root: Path) -> list[ManifestEntry]:
    """Register every supported file in the inbox. Sidecar keys: title, doc_type, layer,
    institution, url, short_name."""
    out: list[ManifestEntry] = []
    if not inbox.exists():
        return out
    for f in sorted(inbox.iterdir()):
        if f.suffix.lower() not in SUPPORTED:
            continue
        sidecar = f.with_suffix(".yaml")
        meta = yaml.safe_load(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
        meta = meta or {}
        doc_type = DocType(meta.get("doc_type", "yonerge"))
        entry = ManifestEntry(
            id=f"inbox-{slugify(meta.get('title', f.stem), 50)}",
            title=meta.get("title", f.stem),
            url=meta.get("url", f"file://{f.name}"),
            doc_type=doc_type,
            layer=int(meta.get("layer", LAYER_BY_TYPE[doc_type])),
            institution=meta.get("institution", "Belirtilmemiş"),
            status="pending",
            source="inbox",
            content_type=f.suffix.lower().lstrip("."),
            meta={
                "inbox_file": f.name,
                **({"short_name": meta["short_name"]} if "short_name" in meta else {}),
            },
        )
        if not sidecar.exists():
            entry.meta["note"] = "yan dosya (.yaml) yok; tür=yonerge, katman=3 varsayıldı"
        suffix = ".html" if f.suffix.lower() == ".htm" else f.suffix.lower()
        entry, changed = manifest.record_download(entry, f.read_bytes(), raw_root, suffix)
        log.info("inbox %s: %s", "yeni sürüm" if changed else "değişmedi", entry.id)
        out.append(entry)
    return out
