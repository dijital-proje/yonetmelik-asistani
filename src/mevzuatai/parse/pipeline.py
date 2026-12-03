"""M2 orchestration: manifest -> units -> articles -> data/processed/<id>.json + report."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from mevzuatai.core.config import Settings
from mevzuatai.core.models import (
    DocType,
    Document,
    DocumentVersion,
    ManifestEntry,
    ParsedDocument,
)
from mevzuatai.core.text import fold
from mevzuatai.ingest.manifest import Manifest
from mevzuatai.parse.locate import locate_articles
from mevzuatai.parse.structure import fallback_sections, parse_articles, parse_items
from mevzuatai.parse.units import (
    Unit,
    pdf_text_chars,
    units_from_docx,
    units_from_html,
    units_from_ocr,
    units_from_pdf,
)

log = logging.getLogger(__name__)

SCANNED_CHARS_PER_PAGE = 80
OCR_LOW_CONFIDENCE = 70.0
_DATE_RE = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})")
_TR_MONTHS = {
    "ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6,
    "temmuz": 7, "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12,
}  # fmt: skip


def parse_tr_date(s: str | None) -> date | None:
    if not s:
        return None
    m = _DATE_RE.search(s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m2 = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", fold(s))
    if m2 and m2.group(2) in _TR_MONTHS:
        return date(int(m2.group(3)), _TR_MONTHS[m2.group(2)], int(m2.group(1)))
    return None


_SHORT_DROP = (
    "yuksekogretim kurumlarinda",
    "yuksekogretim kurumlarinin",
    "yuksekogretim kurumlari",
)


def make_short_name(title: str, doc_type: DocType, law_number: str | None) -> str:
    if doc_type == DocType.KANUN and law_number:
        return f"{law_number} sayılı Kanun"
    words = title.replace(",", "").split()
    # Drop a generic leading phrase so the distinctive part remains.
    folded = fold(title)
    for p in _SHORT_DROP:
        if folded.startswith(p):
            words = words[len(p.split()) :]
            break
    short = " ".join(words)
    short = re.sub(r"\bYönetmeliği\b|\bYönetmelik\b", "Yön.", short)
    short = re.sub(r"\bUsul ve Esaslar(ı)?\b", "U.E.", short)
    short = re.sub(r"\bİlişkin\b", "İlş.", short)
    if len(short) > 48:
        short = " ".join(short.split()[:5]) + "…"
    return short


def student_levels_for(title: str) -> list[str]:
    t = fold(title)
    levels = []
    if "lisansustu" in t or "doktora" in t or "yuksek lisans" in t:
        levels.append("lisansustu")
    if "onlisans" in t or "on lisans" in t or "meslek yuksekokul" in t:
        levels.append("onlisans")
    if re.search(r"(?<!on )(?<!on)lisans(?!ustu)", t):
        levels.append("lisans")
    return levels or ["onlisans", "lisans", "lisansustu"]


@dataclass
class ParseStats:
    doc_id: str
    title: str
    source_format: str
    articles: int = 0
    temporary: int = 0
    additional: int = 0
    repealed: int = 0
    paragraphs: int = 0
    located: int = 0
    ocr: bool = False
    ocr_conf: float | None = None
    fallback: bool = False
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def _units_for(entry: ManifestEntry) -> tuple[list[Unit], str, Path | None, float | None]:
    """Choose the best text source. Returns (units, format, pdf_path, ocr_confidence)."""
    raw = Path(entry.raw_path or "")
    pdf = raw if raw.suffix == ".pdf" else None
    html_path = Path(entry.meta["html_path"]) if entry.meta.get("html_path") else None
    if raw.suffix == ".html":
        html_path = raw
    if html_path and html_path.exists():
        return units_from_html(html_path.read_bytes()), "html", pdf, None
    if pdf:
        pages, chars = pdf_text_chars(pdf)
        if pages and chars / pages < SCANNED_CHARS_PER_PAGE:
            units, conf = units_from_ocr(pdf)
            return units, "ocr", pdf, conf
        return units_from_pdf(pdf), "pdf", pdf, None
    if raw.suffix == ".docx":
        return units_from_docx(raw), "docx", None, None
    raise ValueError(f"desteklenmeyen biçim: {raw.suffix}")


def _header_dates(units: list[Unit]) -> tuple[date | None, date | None]:
    """(accepted_date, rg_date) from a law header block ('Kabul Tarihi : 4/11/1981')."""
    head = " ".join(u.text for u in units[:15])
    acc = re.search(r"Kabul Tarihi\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", head)
    rg = re.search(r"Resm[iî] Gazete\s*:\s*Tarih\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", head)
    return parse_tr_date(acc.group(1) if acc else None), parse_tr_date(rg.group(1) if rg else None)


def _decision_date(units: list[Unit], title: str) -> date | None:
    """Board-decision documents (usul ve esaslar) often state '... tarihli toplantısında'."""
    if d := parse_tr_date(title):
        return d
    text = " ".join(u.text for u in units[:40])
    m = re.search(r"(\d{1,2}[./]\d{1,2}[./]\d{4})\s*tarihli", text)
    return parse_tr_date(m.group(1)) if m else None


def parse_entry(entry: ManifestEntry) -> tuple[ParsedDocument, ParseStats]:
    units, fmt, pdf, ocr_conf = _units_for(entry)
    stats = ParseStats(entry.id, entry.title, fmt, ocr=fmt == "ocr", ocr_conf=ocr_conf)
    articles, warnings = parse_articles(units, entry.id)
    stats.warnings.extend(warnings)
    if len(articles) < 2:
        items = parse_items(units, entry.id)
        if len(items) >= 2:
            articles = items
            stats.warnings.append("madde yerine numaralı bentler (ilke/esas biçimi)")
        else:
            stats.fallback = True
            stats.warnings.append(
                "madde yapısı bulunamadı; başlık/paragraf bazlı bölümler oluşturuldu"
            )
            articles = fallback_sections(units, entry.id)
    if pdf and fmt == "html":
        stats.located = locate_articles(pdf, articles)
    elif fmt in ("pdf", "ocr"):
        stats.located = sum(1 for a in articles if a.page_start)
    if ocr_conf is not None and ocr_conf < OCR_LOW_CONFIDENCE:
        stats.warnings.append(f"OCR güveni düşük ({ocr_conf:.0f}/100)")

    law_number = None
    if entry.doc_type == DocType.KANUN and (m := re.search(r"mvz-1-\d+-(\d+)", entry.id)):
        law_number = m.group(1)
    accepted, rg_from_header = _header_dates(units)
    rg_date = parse_tr_date(entry.meta.get("rg_tarih")) or rg_from_header
    accepted = parse_tr_date(entry.meta.get("kabul_tarihi")) or accepted
    effective = rg_date
    if effective is None and entry.doc_type in (DocType.USUL_ESAS, DocType.YONERGE, DocType.SSS):
        effective = _decision_date(units, entry.title)
        if effective:
            stats.warnings.append("yürürlük tarihi metinden çıkarıldı (karar tarihi)")
    if effective is None:
        stats.warnings.append("yürürlük tarihi bilinmiyor")

    for a in articles:
        if a.valid_from is None:
            a.valid_from = effective

    versions = [
        DocumentVersion(
            version=int(h["version"]),
            sha256=h["sha256"],
            downloaded_at=datetime.fromisoformat(h["downloaded_at"])
            if h.get("downloaded_at")
            else datetime.now(UTC),
            raw_path=h["raw_path"],
        )
        for h in entry.history
    ]
    if entry.sha256 and entry.raw_path:
        versions.append(
            DocumentVersion(
                version=entry.version,
                sha256=entry.sha256,
                downloaded_at=entry.downloaded_at or datetime.now(UTC),
                raw_path=entry.raw_path,
            )
        )
    levels = entry.meta.get("student_levels")
    doc = Document(
        id=entry.id,
        title=entry.title,
        short_name=entry.meta.get("short_name")
        or make_short_name(entry.title, entry.doc_type, law_number),
        doc_type=entry.doc_type,
        layer=entry.layer,
        institution=entry.institution,
        source_url=entry.url,
        rg_date=rg_date,
        rg_number=entry.meta.get("rg_sayi"),
        law_number=law_number,
        accepted_date=accepted,
        effective_date=effective,
        versions=versions,
        sha256=entry.sha256,
        downloaded_at=entry.downloaded_at,
        student_levels=levels.split(",") if levels else student_levels_for(entry.title),
        ocr_used=stats.ocr,
        ocr_quality=ocr_conf,
        parse_warnings=stats.warnings,
    )
    stats.articles = len(articles)
    stats.temporary = sum(a.number.startswith("G") for a in articles)
    stats.additional = sum(a.number.startswith("E") for a in articles)
    stats.repealed = sum(a.repealed for a in articles)
    stats.paragraphs = sum(len(a.paragraphs) for a in articles)
    return ParsedDocument(document=doc, articles=articles), stats


def run_parse(settings: Settings, only: str | None = None) -> list[ParseStats]:
    manifest = Manifest(settings.manifest_path)
    out_dir = settings.processed_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    all_stats: list[ParseStats] = []
    for entry in sorted(manifest.entries.values(), key=lambda e: (e.layer, e.id)):
        if entry.status != "ok" or (only and entry.id != only):
            continue
        try:
            parsed, stats = parse_entry(entry)
            (out_dir / f"{entry.id}.json").write_text(
                parsed.model_dump_json(indent=1), encoding="utf-8"
            )
        except Exception as e:  # report and continue with the other documents
            log.exception("Ayrıştırılamadı %s", entry.id)
            stats = ParseStats(entry.id, entry.title, "?", error=str(e))
        all_stats.append(stats)
        log.info("%s: %d madde (%s)", entry.id, stats.articles, stats.source_format)
    if not only:
        write_report(settings, all_stats)
    return all_stats


def load_parsed(settings: Settings) -> list[ParsedDocument]:
    return [
        ParsedDocument.model_validate_json(p.read_text(encoding="utf-8"))
        for p in sorted(settings.processed_dir.glob("*.json"))
    ]


def write_report(settings: Settings, stats: list[ParseStats]) -> None:
    ok = [s for s in stats if not s.error]
    lines = [
        "# Ayrıştırma Raporu (M2)",
        "",
        f"_Oluşturma: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')} — `make parse` ile yeniden üretilir._",
        "",
        f"- Belge: **{len(stats)}**, başarılı: **{len(ok)}**, hatalı: **{len(stats) - len(ok)}**",
        f"- Toplam madde: **{sum(s.articles for s in ok)}**, fıkra/paragraf: **{sum(s.paragraphs for s in ok)}**",
        f"- Madde yapısı bulunamayan (bölüm bazlı yedek): **{sum(s.fallback for s in ok)}**",
        f"- OCR uygulanan: **{sum(s.ocr for s in ok)}**",
        "",
        "Madde sayılarının orijinal metinle karşılaştırması: `docs/parse_verification.md`",
        "(kabul testi: `tests/test_parse_real.py`).",
        "",
        "| Belge | Kaynak | Madde | Geçici | Ek | Mülga | Fıkra | PDF'te konumlanan | Uyarılar |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for s in stats:
        if s.error:
            lines.append(f"| {s.title[:70]} | – | – | – | – | – | – | – | **HATA:** {s.error} |")
            continue
        loc = f"{s.located}/{s.articles}" if s.source_format in ("html", "pdf", "ocr") else "–"
        lines.append(
            f"| {s.title[:70]} | {s.source_format} | {s.articles} | {s.temporary} | {s.additional} | "
            f"{s.repealed} | {s.paragraphs} | {loc} | {'; '.join(s.warnings)} |"
        )
    path = settings.data_dir.parent / "docs" / "parse_report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (settings.data_dir / "parse_stats.json").write_text(
        json.dumps([s.__dict__ for s in stats], ensure_ascii=False, indent=1), encoding="utf-8"
    )
