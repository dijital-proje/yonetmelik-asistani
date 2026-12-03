import os
from pathlib import Path

import pytest

from mevzuatai.core.models import (
    AmendmentNote,
    Article,
    DocType,
    Document,
    Edge,
    EdgeType,
    ParsedDocument,
)
from mevzuatai.graph.citations import DocumentIndex, amendment_edges, citation_edges
from mevzuatai.graph.store import InMemoryGraphStore, PostgresGraphStore


def _doc(
    doc_id: str, title: str, doc_type: DocType, arts: dict[str, str], law: str | None = None
) -> ParsedDocument:
    return ParsedDocument(
        document=Document(
            id=doc_id,
            title=title,
            doc_type=doc_type,
            layer=1 if doc_type == DocType.KANUN else 2,
            institution="x",
            law_number=law,
        ),
        articles=[
            Article(id=f"{doc_id}:md{n}", document_id=doc_id, number=n, text=t)
            for n, t in arts.items()
        ],
    )


KANUN = _doc(
    "k2547", "Yükseköğretim Kanunu", DocType.KANUN,
    {"5": "Ana ilkeler.", "44": "Süreler.", "46": "Katkı payı.", "E3": "Ek madde.", "G2": "Geçici.",
     "54": "Bu Kanunun 44 üncü maddesine göre ve 657 sayılı Devlet Memurları Kanununun 48 inci maddesinde."},
    law="2547",
)  # fmt: skip
YON = _doc(
    "yon", "Lisansüstü Eğitim ve Öğretim Yönetmeliği", DocType.YONETMELIK,
    {
        "2": "(1) Bu Yönetmelik 4/11/1981 tarihli ve 2547 sayılı Yükseköğretim Kanununun 44 üncü maddesinin (c) fıkrasına dayanılarak hazırlanmıştır.",
        "5": "(1) (Değişik:RG-14/4/2020-31099) Bu Yönetmeliğin 9 uncu maddesi ile 2547 sayılı Kanunun 5 inci maddesinin birinci fıkrasının (ı) bendine ve 46 ncı maddesine uyulur.",
        "9": "(1) 2547 sayılı Kanunun 44 üncü ve 46 ncı maddelerine göre; bu Kanunun ek 3 üncü maddesi ve geçici 2 nci madde saklıdır.",
        "10": "(1) 5 inci maddede belirtilen süre içinde 657 sayılı Kanunun 4 üncü maddesi uygulanmaz.",
        "11": "(1) Bu maddenin (b) bendi saklıdır; 11 inci madde uygulanır.",
        "12": "(1) 2547 sayılı Kanuna 4702 sayılı Kanunla 46 ncı maddesine eklenen hüküm uygulanır.",
    },
)  # fmt: skip
YON.articles[0].title = "Dayanak"
YON.articles[1].amendments = [AmendmentNote(kind="degisik", raw="(Değişik:RG-14/4/2020-31099)")]


def _edges() -> dict[tuple[str, str | None], Edge]:
    index = DocumentIndex([KANUN, YON])
    edges, _ = citation_edges(YON, index)
    e2, _ = citation_edges(KANUN, index)
    return {(e.source, e.target): e for e in edges + e2}


def test_basis_article_creates_dayanagidir_edge() -> None:
    e = _edges()[("yon:md2", "k2547:md44")]
    assert e.edge_type == EdgeType.DAYANAGIDIR
    assert "(f.c)" in (e.target_hint or "")


def test_explicit_internal_and_chained_references() -> None:
    edges = _edges()
    assert ("yon:md5", "yon:md9") in edges  # "Bu Yönetmeliğin 9 uncu maddesi"
    assert ("yon:md5", "k2547:md5") in edges  # explicit law number
    assert ("yon:md5", "k2547:md46") in edges  # chained "... (ı) bendine ve 46 ncı maddesine"
    assert ("yon:md10", "yon:md5") in edges  # bare reference -> same document


def test_enumeration_and_bu_kanun_in_regulation() -> None:
    edges = _edges()
    assert ("yon:md9", "k2547:md44") in edges and ("yon:md9", "k2547:md46") in edges
    # "bu Kanunun ek 3 üncü maddesi" inside a regulation refers to the law named before
    assert ("yon:md9", "k2547:mdE3") in edges
    assert ("yon:md9", "k2547:mdG2") in edges


def test_out_of_corpus_law_is_unresolved_with_hint() -> None:
    edges = _edges()
    e = edges[("yon:md10", None)]
    assert e.target_hint and e.target_hint.startswith("657 sayılı Kanun md. 4")
    assert e.confidence == 0.0


def test_self_reference_skipped_and_instrumental_amender() -> None:
    edges = _edges()
    assert not any(s == "yon:md11" and t == "yon:md11" for s, t in edges)
    assert ("yon:md12", "k2547:md46") in edges  # 4702 is the amending act, not the target


def test_law_internal_reference() -> None:
    edges = _edges()
    assert ("k2547:md54", "k2547:md44") in edges
    assert edges[("k2547:md54", None)].target_hint.startswith("657 sayılı Kanun md. 48")  # type: ignore[union-attr]


def test_amendment_edges_use_external_nodes() -> None:
    edges = amendment_edges(YON)
    assert edges[0].source == "ext:rg:2020-04-14:31099"
    assert edges[0].target == "yon:md5" and edges[0].edge_type == EdgeType.DEGISTIRIR


def _sample_edges() -> list[Edge]:
    return [
        Edge(
            source="a",
            target="b",
            edge_type=EdgeType.ATIF_YAPAR,
            method="regex",
            confidence=0.9,
            raw="x",
        ),
        Edge(
            source="a",
            target="c",
            edge_type=EdgeType.DAYANAGIDIR,
            method="regex",
            confidence=0.9,
            raw="y",
        ),
        Edge(
            source="ext:rg:1",
            target="a",
            edge_type=EdgeType.DEGISTIRIR,
            method="regex",
            confidence=1,
            raw="z",
        ),
    ]


def _check_store(store) -> None:  # type: ignore[no-untyped-def]
    store.clear()
    store.add_edges(_sample_edges())
    assert {e.target for e in store.neighbors("a")} == {"b", "c"}
    assert [e.target for e in store.neighbors("a", [EdgeType.DAYANAGIDIR])] == ["c"]
    assert [e.source for e in store.neighbors("a", direction="in")] == ["ext:rg:1"]
    assert len(store.all_edges()) == 3
    store.clear()
    assert store.all_edges() == []


def test_in_memory_store_roundtrip(tmp_path: Path) -> None:
    s = InMemoryGraphStore(tmp_path / "e.jsonl")
    s.add_edges(_sample_edges())
    s.save()
    assert len(InMemoryGraphStore(tmp_path / "e.jsonl").all_edges()) == 3
    _check_store(InMemoryGraphStore())


def test_sql_store_on_sqlite(tmp_path: Path) -> None:
    _check_store(PostgresGraphStore(f"sqlite:///{tmp_path / 'g.db'}"))


@pytest.mark.integration
def test_postgres_store() -> None:
    url = os.environ.get(
        "MEVZUATAI_TEST_DATABASE_URL",
        "postgresql+psycopg://mevzuatai:mevzuatai@localhost:5433/mevzuatai_test",
    )
    from sqlalchemy import create_engine, text

    admin = create_engine(url.rsplit("/", 1)[0] + "/mevzuatai", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname='mevzuatai_test'")).first():
            c.execute(text("CREATE DATABASE mevzuatai_test"))
    _check_store(PostgresGraphStore(url))
