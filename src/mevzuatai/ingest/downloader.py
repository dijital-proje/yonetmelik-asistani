"""Download discovered documents and record them in the manifest."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from mevzuatai.core.models import ManifestEntry
from mevzuatai.ingest.http import FetchResult, PoliteClient
from mevzuatai.ingest.manifest import Manifest
from mevzuatai.ingest.sources import Candidate, MevzuatKey

log = logging.getLogger(__name__)

_RG_RE = re.compile(
    r"Resm[iî] Gazete Tarihi:\s*(\d{1,2}\.\d{1,2}\.\d{4})\s*Resm[iî] Gazete Sayısı:\s*(\d+(?:\s*\(\w+\))?)"
)
_KABUL_RE = re.compile(r"Kabul Tarihi:\s*(\d{1,2}\.\d{1,2}\.\d{4})")


@dataclass
class MevzuatDetail:
    pdf_url: str | None
    doc_url: str | None
    rg_date: str | None
    rg_number: str | None
    accepted_date: str | None


def parse_detail_page(html: str, base_url: str) -> MevzuatDetail:
    soup = BeautifulSoup(html, "lxml")
    pdf_url = doc_url = None
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, str(a["href"]))
        low = href.lower()
        if "/mevzuatmetin/" in low and low.endswith(".pdf") and not pdf_url:
            pdf_url = href
        elif "/mevzuatmetin/" in low and low.endswith((".doc", ".docx")) and not doc_url:
            doc_url = href
    text = " ".join(soup.get_text(" ").split())
    m = _RG_RE.search(text)
    k = _KABUL_RE.search(text)
    return MevzuatDetail(
        pdf_url=pdf_url,
        doc_url=doc_url,
        rg_date=m.group(1) if m else None,
        rg_number=m.group(2).strip() if m else None,
        accepted_date=k.group(1) if k else None,
    )


def _suffix_for(res: FetchResult) -> str:
    ct = res.content_type.lower()
    url = res.final_url.lower()
    if "pdf" in ct or url.endswith(".pdf") or res.content[:5] == b"%PDF-":
        return ".pdf"
    if "wordprocessingml" in ct or url.endswith(".docx"):
        return ".docx"
    if "msword" in ct or url.endswith(".doc"):
        return ".doc"
    return ".html"


def _base_entry(c: Candidate) -> ManifestEntry:
    assert c.doc_type is not None and c.layer is not None and c.institution is not None
    meta = dict(c.meta)
    meta["origin"] = c.origin
    if c.short_name:
        meta["short_name"] = c.short_name
    if c.student_levels:
        meta["student_levels"] = ",".join(c.student_levels)
    return ManifestEntry(
        id=c.doc_id,
        title=c.title,
        url=c.url,
        doc_type=c.doc_type,
        layer=c.layer,
        institution=c.institution,
        status="pending",
        meta=meta,
    )


def _looks_valid(res: FetchResult, suffix: str) -> str | None:
    if res.status >= 400:
        return f"HTTP {res.status}"
    if suffix == ".pdf" and not res.content.startswith(b"%PDF-"):
        return "PDF bekleniyordu, farklı içerik geldi"
    if len(res.content) < 500:
        return f"içerik çok kısa ({len(res.content)} bayt)"
    return None


def download_candidate(
    client: PoliteClient, manifest: Manifest, c: Candidate, raw_root: Path
) -> ManifestEntry:
    entry = _base_entry(c)
    try:
        if c.mevzuat:
            return _download_mevzuat(client, manifest, c.mevzuat, entry, raw_root)
        res = client.fetch(c.url)
        suffix = _suffix_for(res)
        if problem := _looks_valid(res, suffix):
            raise RuntimeError(problem)
        entry.content_type = res.content_type
        entry.meta["final_url"] = res.final_url
        if "resmigazete.gov.tr" in c.url:
            if m := re.search(r"/(\d{4})(\d{2})(\d{2})-\d+\.(?:htm|pdf)", c.url):
                entry.meta["rg_tarih"] = f"{m.group(3)}.{m.group(2)}.{m.group(1)}"
            entry.meta["note"] = (
                "Resmî Gazete ilk yayım metni; sonraki değişiklikler işlenmemiş olabilir"
            )
        entry, changed = manifest.record_download(entry, res.content, raw_root, suffix)
        log.info("%s %s", "YENİ SÜRÜM" if changed else "değişmedi", entry.id)
        return entry
    except Exception as e:
        log.error("İndirilemedi %s: %s", c.url, e)
        prev = manifest.get(entry.id)
        if prev and prev.raw_path:
            prev.reason = f"son indirme denemesi başarısız: {e}"
            manifest.upsert(prev)
            return prev
        entry.status = "failed"
        entry.reason = str(e)
        manifest.upsert(entry)
        return entry


def _download_mevzuat(
    client: PoliteClient, manifest: Manifest, key: MevzuatKey, entry: ManifestEntry, raw_root: Path
) -> ManifestEntry:
    detail_res = client.fetch(key.detail_url, use_cache=False)
    if detail_res.status >= 400:
        raise RuntimeError(f"detay sayfası HTTP {detail_res.status}")
    detail = parse_detail_page(detail_res.text, detail_res.final_url)
    if detail.rg_date:
        entry.meta["rg_tarih"] = detail.rg_date
    if detail.rg_number:
        entry.meta["rg_sayi"] = detail.rg_number
    if detail.accepted_date:
        entry.meta["kabul_tarihi"] = detail.accepted_date
    entry.meta["detail_url"] = key.detail_url

    # Structured HTML text (used by the parser as a cross-check / fallback).
    iframe = client.fetch(key.iframe_url, use_cache=False)
    iframe_ok = iframe.status < 400 and len(iframe.content) > 1000

    primary: FetchResult | None = None
    if detail.pdf_url:
        pdf = client.fetch(detail.pdf_url, use_cache=False)
        if _looks_valid(pdf, ".pdf") is None:
            primary = pdf
            entry.url = detail.pdf_url
        else:
            entry.meta["pdf_error"] = _looks_valid(pdf, ".pdf") or ""
    if primary is None and not iframe_ok:
        raise RuntimeError("ne PDF ne de HTML metni alınabildi")

    if primary is not None:
        entry.content_type = "application/pdf"
        entry, changed = manifest.record_download(entry, primary.content, raw_root, ".pdf")
    else:
        entry.content_type = "text/html"
        entry.meta["note"] = "PDF yok; mevzuat.gov.tr HTML metni kullanıldı"
        entry, changed = manifest.record_download(entry, iframe.content, raw_root, ".html")
        if detail.doc_url and entry.raw_path:
            doc = client.fetch(detail.doc_url, use_cache=False)
            if doc.status < 400 and len(doc.content) > 1000:
                suffix = ".docx" if detail.doc_url.lower().endswith(".docx") else ".doc"
                doc_path = Path(entry.raw_path).with_suffix(suffix)
                doc_path.write_bytes(doc.content)
                entry.meta["doc_path"] = str(doc_path)
    if iframe_ok and entry.raw_path:
        html_path = Path(entry.raw_path).with_suffix(".html")
        html_path.write_bytes(iframe.content)
        entry.meta["html_path"] = str(html_path)
    log.info("%s %s", "YENİ SÜRÜM" if changed else "değişmedi", entry.id)
    return entry
