from pathlib import Path

import httpx
import respx

from mevzuatai.core.models import DocType, ManifestEntry
from mevzuatai.core.text import fold, tr_title
from mevzuatai.ingest.downloader import parse_detail_page
from mevzuatai.ingest.http import PoliteClient
from mevzuatai.ingest.inbox import process_inbox
from mevzuatai.ingest.manifest import Manifest
from mevzuatai.ingest.sources import (
    MevzuatKey,
    discover_link_page,
    infer_doc_type,
    is_relevant,
    parse_mevzuat_key,
)

RULES = [
    {"pattern": "katki pay", "doc_type": "cb_karari"},
    {"pattern": "yonetmeli", "doc_type": "yonetmelik"},
    {"pattern": "usul ve esas", "doc_type": "usul_esas"},
    {"pattern": "esaslar", "doc_type": "usul_esas"},
    {"pattern": "kanun", "doc_type": "kanun"},
]


def test_fold_and_title() -> None:
    assert fold("YÜKSEKÖĞRETİM Kurumları") == "yuksekogretim kurumlari"
    assert tr_title("YÜKSEKÖĞRETİM KANUNU VE İLGİLİ") == "Yükseköğretim Kanunu ve İlgili"


def test_parse_mevzuat_key_variants() -> None:
    assert parse_mevzuat_key("http://www.mevzuat.gov.tr/MevzuatMetin/1.5.2547.pdf") == MevzuatKey(
        1, 5, 2547
    )
    assert parse_mevzuat_key(
        "http://www.mevzuat.gov.tr/Metin.Aspx?MevzuatKod=7.5.21510&MevzuatIliski=0"
    ) == MevzuatKey(7, 5, 21510)
    assert parse_mevzuat_key(
        "https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=13948&amp;MevzuatTur=7&amp;MevzuatTertip=5"
    ) == MevzuatKey(7, 5, 13948)
    assert parse_mevzuat_key(
        "https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.21510.pdf"
    ) == MevzuatKey(7, 5, 21510)
    assert parse_mevzuat_key("https://egitim.yok.gov.tr/tr/document/474") is None


def test_infer_doc_type_uses_title_tail() -> None:
    t = "2547 Sayılı Yükseköğretim Kanunu'nun 58. Maddesine Göre Döner Sermaye Esaslarına İlişkin Yönetmelik"
    assert infer_doc_type(t, RULES, None) == DocType.YONETMELIK
    assert infer_doc_type("Yükseköğretim Kanunu", RULES, 1) == DocType.KANUN
    assert (
        infer_doc_type("Uzaktan Öğretime İlişkin Usul ve Esaslar", RULES, None) == DocType.USUL_ESAS
    )
    assert (
        infer_doc_type("2025-2026 ... Katkı Payları ve Öğrenim Ücretleri", RULES, None)
        == DocType.CB_KARARI
    )


def test_relevance_filter() -> None:
    rel = {"include_keywords": ["ogrenci", "lisans"], "exclude_keywords": ["personel"]}
    assert is_relevant("Lisansüstü Eğitim ve Öğretim Yönetmeliği", "include_and_exclude", rel)[0]
    ok, why = is_relevant("Yükseköğretim Personel Kanunu", "include_and_exclude", rel)
    assert not ok and "personel" in why
    assert not is_relevant("Doçentlik Yönetmeliği", "include_and_exclude", rel)[0]
    assert is_relevant("Doçentlik Yönetmeliği", "exclude_only", rel)[0]


def test_parse_detail_page() -> None:
    html = """<html><body>
    <a href="https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.21510.pdf">PDF</a>
    <a href="https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.21510.doc">DOC</a>
    <div>Resmî Gazete Tarihi: 20.04.2016 Resmî Gazete Sayısı: 29690   </div></body></html>"""
    d = parse_detail_page(html, "https://www.mevzuat.gov.tr/mevzuat")
    assert d.pdf_url and d.pdf_url.endswith("7.5.21510.pdf")
    assert d.doc_url and d.doc_url.endswith(".doc")
    assert d.rg_date == "20.04.2016"
    assert d.rg_number == "29690"


def _entry(doc_id: str = "x") -> ManifestEntry:
    return ManifestEntry(
        id=doc_id,
        title="T",
        url="u",
        doc_type=DocType.YONETMELIK,
        layer=2,
        institution="YÖK",
        status="pending",
    )


def test_manifest_versioning(tmp_path: Path) -> None:
    m = Manifest(tmp_path / "manifest.jsonl")
    e, changed = m.record_download(_entry(), b"%PDF-1 aaa", tmp_path / "raw", ".pdf")
    assert changed and e.version == 1
    e, changed = m.record_download(_entry(), b"%PDF-1 aaa", tmp_path / "raw", ".pdf")
    assert not changed and e.version == 1
    e, changed = m.record_download(_entry(), b"%PDF-1 bbb", tmp_path / "raw", ".pdf")
    assert changed and e.version == 2
    assert len(e.history) == 1 and e.history[0]["version"] == "1"
    m.save()
    reloaded = Manifest(tmp_path / "manifest.jsonl")
    assert reloaded.get("x") is not None
    assert reloaded.get("x").version == 2  # type: ignore[union-attr]
    assert (tmp_path / "raw" / "x" / "v1.pdf").exists()


def test_manifest_fresh_clone_keeps_version(tmp_path: Path) -> None:
    """A committed manifest whose raw file lives on another machine must not bump the version."""
    m = Manifest(tmp_path / "manifest.jsonl")
    e, _ = m.record_download(_entry(), b"%PDF-1 aaa", tmp_path / "other_machine", ".pdf")
    m.save()
    (tmp_path / "other_machine" / "x" / "v1.pdf").unlink()  # raw files are not in git
    clone = Manifest(tmp_path / "manifest.jsonl")
    e, changed = clone.record_download(_entry(), b"%PDF-1 aaa", tmp_path / "raw", ".pdf")
    assert not changed and e.version == 1 and e.history == []
    assert e.raw_path == str(tmp_path / "raw" / "x" / "v1.pdf")
    assert (tmp_path / "raw" / "x" / "v1.pdf").read_bytes() == b"%PDF-1 aaa"


def test_inbox_with_sidecar(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "fakulte.pdf").write_bytes(b"%PDF-1.4 test")
    (inbox / "fakulte.yaml").write_text(
        "title: Fakülte Staj Yönergesi\ndoc_type: yonerge\nlayer: 4\ninstitution: Fakülte\n",
        encoding="utf-8",
    )
    m = Manifest(tmp_path / "manifest.jsonl")
    out = process_inbox(inbox, m, tmp_path / "raw")
    assert len(out) == 1
    assert out[0].layer == 4 and out[0].source == "inbox"
    assert out[0].id == "inbox-fakulte-staj-yonergesi"


@respx.mock
def test_link_page_discovery_and_robots(tmp_path: Path) -> None:
    respx.get("https://example.gov.tr/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nDisallow: /gizli\n")
    )
    respx.get("https://example.gov.tr/mevzuat").mock(
        return_value=httpx.Response(
            200,
            html="""<a href="https://www.mevzuat.gov.tr/MevzuatMetin/1.5.2547.pdf">Yükseköğretim Kanunu</a>
            <a href="/tr/document/474">Uzaktan Öğretime İlişkin Usul ve Esaslar</a>
            <a href="/tr/page/1">Daire Başkanı sayfası</a>""",
        )
    )
    with PoliteClient("test-agent", delay=0) as c:
        found = discover_link_page(c, "https://example.gov.tr/mevzuat", "t")
        assert not c.allowed("https://example.gov.tr/gizli/x")
    assert [f.title for f in found] == [
        "Yükseköğretim Kanunu",
        "Uzaktan Öğretime İlişkin Usul ve Esaslar",
    ]
    assert found[0].mevzuat == MevzuatKey(1, 5, 2547)
    assert found[1].url == "https://example.gov.tr/tr/document/474"


def test_local_ingest_downloads_only_university_sources(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from mevzuatai.core.config import Settings
    from mevzuatai.ingest import pipeline

    seen = []

    def fake(client, manifest, c, raw_root):  # type: ignore[no-untyped-def]
        seen.append((c.institution, c.layer))
        return ManifestEntry(id=c.doc_id, title=c.title, url=c.url, doc_type=c.doc_type,
                             layer=c.layer, institution=c.institution, status="ok")  # fmt: skip

    def no_discovery(*a: object) -> None:
        raise AssertionError("discovery must not run")

    monkeypatch.setattr(pipeline, "discover", no_discovery)
    monkeypatch.setattr(pipeline, "download_candidate", fake)
    report = pipeline.run_ingest(Settings(_env_file=None, data_dir=tmp_path), local_only=True)
    assert seen.count(("Fırat Üniversitesi", 3)) == 9 and ("Cumhurbaşkanlığı", 1) in seen
    assert report["selected"] == len(seen) == 10
    assert not (tmp_path / "discovery_report.json").exists()
