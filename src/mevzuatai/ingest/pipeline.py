"""M1 orchestration: discover -> download -> inbox -> manifest + reports."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mevzuatai.core.config import Settings, load_yaml
from mevzuatai.core.models import DocType, ManifestEntry
from mevzuatai.ingest.downloader import download_candidate
from mevzuatai.ingest.http import PoliteClient
from mevzuatai.ingest.inbox import process_inbox
from mevzuatai.ingest.manifest import Manifest
from mevzuatai.ingest.sources import Candidate, DiscoveryResult, discover

log = logging.getLogger(__name__)


def local_candidates(cfg: dict[str, Any]) -> list[Candidate]:
    out = []
    for item in cfg.get("local_sources", []):
        url = str(item.get("url", "TODO"))
        if url.startswith("TODO") or str(item.get("title", "")).startswith("TODO"):
            continue
        out.append(
            Candidate(
                title=item["title"],
                url=url,
                origin="local_sources",
                doc_type=DocType(item["doc_type"]),
                layer=int(item["layer"]),
                institution=item.get("institution", "Belirtilmemiş"),
                short_name=item.get("short_name"),
                student_levels=list(item.get("student_levels", [])),
            )
        )
    return out


def run_ingest(
    settings: Settings, limit: int | None = None, local_only: bool = False
) -> dict[str, Any]:
    """local_only: just the university/faculty sources and the inbox; no discovery, no reports."""
    cfg = load_yaml("sources.yaml", settings.config_dir)
    crawler = cfg.get("crawler", {})
    manifest = Manifest(settings.manifest_path)
    raw_root = settings.raw_dir
    with PoliteClient(
        settings.user_agent,
        cache_dir=settings.data_dir / "cache" / "http",
        delay=float(crawler.get("delay_seconds", 2.0)),
        retries=int(crawler.get("retries", 3)),
        timeout=float(crawler.get("timeout_seconds", 90)),
    ) as client:
        result = DiscoveryResult([], [], []) if local_only else discover(client, cfg)
        candidates = result.selected + local_candidates(cfg)
        if limit:
            candidates = candidates[:limit]
        entries: list[ManifestEntry] = []
        for i, c in enumerate(candidates, 1):
            log.info("[%d/%d] %s", i, len(candidates), c.title)
            entries.append(download_candidate(client, manifest, c, raw_root))
            manifest.save()  # persist progress incrementally
    entries.extend(process_inbox(settings.data_dir / "inbox", manifest, raw_root))
    manifest.save()

    failed = [
        {"id": e.id, "title": e.title, "url": e.url, "reason": e.reason}
        for e in manifest.entries.values()
        if e.status == "failed"
    ]
    report: dict[str, Any] = {
        "run_at": datetime.now(UTC).isoformat(),
        "selected": len(candidates),
        "manifest_summary": manifest.summary(),
        "failed": failed,
        "rejected": [
            {"title": c.title, "url": c.url, "origin": c.origin, "reason": r}
            for c, r in result.rejected
        ],
        "discovery_errors": [{"source": s, "error": e} for s, e in result.errors],
    }
    if local_only:  # the reports describe a full run; keep them
        return report
    (settings.data_dir / "discovery_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_manual_downloads(settings, failed)
    write_ingest_report(settings, manifest, report)
    return report


def write_ingest_report(settings: Settings, manifest: Manifest, report: dict[str, Any]) -> None:
    entries = sorted(manifest.entries.values(), key=lambda e: (e.layer, e.doc_type, e.title))
    lines = [
        "# Veri Toplama Raporu (M1)",
        "",
        f"_Son çalıştırma: {report['run_at'][:16].replace('T', ' ')} UTC — `make ingest` ile yeniden üretilir._",
        "",
        f"- Manifest durumu: {report['manifest_summary']}",
        f"- Elenen aday: {len(report['rejected'])} (öğrenci dışı konu veya yinelenen)",
        f"- Keşif hataları: {len(report['discovery_errors'])}",
        "",
        "## İndirilen belgeler",
        "",
        "| Katman | Tür | Belge | Biçim | RG tarihi | Sürüm | Durum |",
        "|---:|---|---|---|---|---:|---|",
    ]
    for e in entries:
        fmt = Path(e.raw_path).suffix.lstrip(".") if e.raw_path else "–"
        lines.append(
            f"| {e.layer} | {e.doc_type.value} | [{e.title}]({e.url}) | {fmt} | "
            f"{e.meta.get('rg_tarih', '–')} | {e.version} | {e.status}{' – ' + e.reason if e.reason else ''} |"
        )
    lines += ["", "## Elenen adaylar", "", "| Belge | Kaynak | Neden |", "|---|---|---|"]
    lines += [f"| {r['title']} | {r['origin']} | {r['reason']} |" for r in report["rejected"]]
    if report["discovery_errors"]:
        lines += ["", "## Keşif hataları", ""]
        lines += [f"- {d['source']}: {d['error']}" for d in report["discovery_errors"]]
    path = settings.data_dir.parent / "docs" / "ingest_report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_manual_downloads(settings: Settings, failed: list[dict[str, Any]]) -> None:
    lines = [
        "# Elle indirilmesi gereken belgeler",
        "",
        "Otomatik indirme başarısız olan belgeler. Dosyayı indirip `data/inbox/` klasörüne",
        "bırakın; isteğe bağlı olarak aynı adlı bir `.yaml` dosyasıyla `title`, `doc_type`,",
        "`layer`, `institution`, `url` bilgilerini verin. Sonra `make ingest` çalıştırın.",
        "",
    ]
    if not failed:
        lines.append("_Şu anda elle indirme gerektiren belge yok._")
    else:
        lines += ["| Belge | URL | Neden |", "|---|---|---|"]
        lines += [f"| {f['title']} | {f['url']} | {f['reason']} |" for f in failed]
    (settings.data_dir / "MANUAL_DOWNLOADS.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
