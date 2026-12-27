from collections.abc import Sequence
from datetime import date
from typing import Any

from mevzuatai.core.interfaces import SearchHit, SparseVector
from mevzuatai.core.models import (
    Article,
    DocType,
    Document,
    Edge,
    EdgeType,
    Paragraph,
    ParsedDocument,
)
from mevzuatai.eval.metrics import hit_at_k, mrr, ndcg_at_k, recall_at_k
from mevzuatai.graph.store import InMemoryGraphStore
from mevzuatai.index.chunking import chunk_document
from mevzuatai.index.qdrant_store import build_filter
from mevzuatai.index.sparse import BM25SparseEncoder, tokenize
from mevzuatai.retrieval.retriever import (
    ArticleRegistry,
    RetrievalConfig,
    Retriever,
    SynonymExpander,
)


def _doc() -> ParsedDocument:
    long_pars = [Paragraph(number=i, text=f"({i}) " + "kelime " * 150) for i in range(1, 5)]
    arts = [
        Article(id="d:md1", document_id="d", number="1", title="Amaç", text="(1) Amaç budur.",
                paragraphs=[Paragraph(number=1, text="(1) Amaç budur.")]),
        Article(id="d:md2", document_id="d", number="2", title="Uzun", text="\n".join(p.text for p in long_pars),
                paragraphs=long_pars),
        Article(id="d:md3", document_id="d", number="3", text="(Mülga:RG-1/1/2020-1)", repealed=True,
                paragraphs=[]),
    ]  # fmt: skip
    return ParsedDocument(
        document=Document(id="d", title="Örnek Yönetmelik", short_name="Örnek Yön.", doc_type=DocType.YONETMELIK,
                          layer=2, institution="YÖK", effective_date=date(2020, 1, 1)),
        articles=arts,
    )  # fmt: skip


def test_chunking_strategies() -> None:
    d = _doc()
    art = chunk_document(d, "article")
    assert art[0].id == "d:md1#a" and art[0].text.startswith("Örnek Yön., md. 1 – Amaç")
    assert len([c for c in art if c.article_id == "d:md2"]) >= 2  # long article split
    assert not any(c.article_id == "d:md3" for c in art)  # repealed, empty
    par = chunk_document(d, "paragraph")
    assert [c.paragraph for c in par if c.article_id == "d:md2"] == [1, 2, 3, 4]
    fixed = chunk_document(d, "fixed")
    assert all(len(c.text.split()) <= 200 for c in fixed) and len(fixed) >= 3


def test_turkish_tokenizer_and_bm25() -> None:
    assert tokenize("Öğrencilerin kayıtları SİLİNİR ve") == ["ogren", "kayit", "silin"]
    enc = BM25SparseEncoder().fit(["azami öğrenim süresi yedi yıl", "katkı payı ödenir"])
    d1, d2 = enc.encode_documents(["azami öğrenim süresi yedi yıl", "katkı payı ödenir"])
    q = enc.encode_query("azami süre nedir")
    qset = set(q.indices)

    def score(d: SparseVector) -> float:
        return sum(v for i, v in zip(d.indices, d.values, strict=True) if i in qset)

    assert score(d1) > score(d2) == 0


def test_synonym_expansion_word_boundaries() -> None:
    exp = SynonymExpander({"çap": ["çift anadal"], "af": ["öğrenci affı"]})
    q, added = exp.expand("ÇAP için şartlar")
    assert added == ["çift anadal"] and "çift anadal" in q
    assert exp.expand("kapsamı nedir, ifade et")[1] == []  # no substring matches


def test_colloquial_words_are_replaced_by_the_official_term() -> None:
    from pathlib import Path

    exp = SynonymExpander.from_yaml(Path(__file__).resolve().parents[1] / "config/synonyms.yaml")
    assert exp.standardize("vize notu nun kaçı alınır") == (
        "ara sınav notu nun kaçı alınır",
        {"vize": "ara sınav"},
    )
    assert exp.standardize("Vizeye girmezsem finale girebilir miyim?")[0] == (
        "ara sınava girmezsem genel sınava girebilir miyim?"
    )
    assert exp.standardize("Final sınavı ne zaman?")[0] == "genel sınav ne zaman?"
    same = "Bütün dersler, bütçe ve finansman için revize edildi mi?"
    assert exp.standardize(same) == (same, {})
    assert exp.expand("Büte kimler girebilir?")[0].startswith("bütünleme sınavına kimler")


def test_university_articles_are_also_indexed_by_paragraph() -> None:
    d = _doc()
    before = [c.id for c in chunk_document(d, "article")]
    d.document.layer = 3
    ids = [c.id for c in chunk_document(d, "article")]
    assert ids[: len(before)] == before and len(ids) == len(set(ids))
    assert ids[len(before) :] == [f"d:md2#p{i}" for i in range(1, 5)]  # md1 has one paragraph


def test_qdrant_filter_building() -> None:
    f = build_filter(
        {
            "layers": [1, 2],
            "student_level": "lisans",
            "ref_date": 20180901,
            "exclude_repealed": True,
        }
    )
    assert f is not None and f.must and f.must_not
    assert len(f.must) == 3 and len(f.must_not) == 2
    assert build_filter(None) is None


def test_metrics() -> None:
    ranked = ["a", "b~2", "c", "d"]
    assert hit_at_k(ranked, ["b"], 1) == 0 and hit_at_k(ranked, ["b"], 2) == 1
    assert mrr(ranked, ["c"]) == 1 / 3
    assert recall_at_k(ranked, ["a", "z"], 5) == 0.5
    assert abs(ndcg_at_k(ranked, ["a"], 10) - 1.0) < 1e-9
    # document-level gold ("any article of this document")
    assert hit_at_k(["x:md1", "doc7:md3"], ["doc:doc7"], 2) == 1
    assert hit_at_k(["doc70:md1"], ["doc:doc7"], 1) == 0


class FakeStore:
    """Dense: returns preset order; sparse: returns a different order."""

    def __init__(self, dense: list[str], sparse: list[str]) -> None:
        self.dense, self.sparse = dense, sparse
        self.last_filters: dict[str, Any] | None = None

    def _hits(self, ids: list[str]) -> list[SearchHit]:
        return [
            SearchHit(id=f"{i}#a", score=1.0, payload={"article_id": i, "text": f"metin {i}"})
            for i in ids
        ]

    def search_dense(
        self, collection: str, vector: Sequence[float], limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]:
        self.last_filters = filters
        return self._hits(self.dense)

    def search_sparse(
        self, collection: str, vector: SparseVector, limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]:
        return self._hits(self.sparse)

    def recreate(self, collection: str, dim: int) -> None: ...

    def upsert(self, *a: Any) -> None: ...


class FakeEmbedder:
    name, dim = "fake", 2

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.0, 1.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0, 1.0]


class FakeReranker:
    name = "fake"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        return [10.0 if "md2" in p else 0.0 for p in passages]


def _registry() -> ArticleRegistry:
    law = ParsedDocument(
        document=Document(id="k", title="Kanun", short_name="K", doc_type=DocType.KANUN, layer=1, institution="TBMM"),
        articles=[Article(id="k:md9", document_id="k", number="9", text="Kanun hükmü", valid_from=date(2023, 1, 1))],
    )  # fmt: skip
    return ArticleRegistry([_doc(), law])


def test_retriever_fusion_rerank_expansion_and_warnings() -> None:
    graph = InMemoryGraphStore()
    graph.add_edges(
        [
            Edge(
                source="d:md2",
                target="k:md9",
                edge_type=EdgeType.ATIF_YAPAR,
                method="regex",
                confidence=1,
                raw="",
            )
        ]
    )
    store = FakeStore(dense=["d:md1", "d:md2"], sparse=["d:md2", "k:md9"])
    cfg = RetrievalConfig(final_k=2)
    r = Retriever(
        cfg,
        store,
        _registry(),
        FakeEmbedder(),
        reranker=FakeReranker(),
        graph=graph,
        collection="c",
    )  # type: ignore[arg-type]
    res = r.retrieve("soru", {"ref_date": date(2020, 6, 1)})
    ids = [a.article.id for a in res.articles]
    assert ids[0] == "d:md2"  # reranker wins
    assert store.last_filters and store.last_filters["ref_date"] == 20200601
    # k:md9 falls outside final_k=2 after reranking and returns via citation expansion
    assert ids == ["d:md2", "d:md1", "k:md9"]
    k9 = res.articles[2]
    assert k9.via == "citation" and k9.cited_from == "d:md2"
    assert "referans_tarihinden_sonra_degismis" in k9.warnings
    # hierarchy sort puts the law first
    assert res.hierarchy_sorted()[0].article.id == "k:md9"


def test_retriever_ablation_switches() -> None:
    store = FakeStore(dense=["d:md1"], sparse=["d:md2"])
    cfg = RetrievalConfig(dense=False, rerank=False, citation_expansion=False, date_filter=False)
    r = Retriever(cfg, store, _registry(), None, collection="c")  # type: ignore[arg-type]
    res = r.retrieve("soru", {"ref_date": date(2020, 6, 1)})
    assert [a.article.id for a in res.articles] == ["d:md2"]
    assert "ref_date" not in res.debug["filters"]


def _uni_docs() -> list[ParsedDocument]:
    def doc(id_: str, layer: int, inst: str, eff: date, levels: list[str]) -> ParsedDocument:
        text = f"(1) Ara sınavın başarı notuna katkısı {id_} kuralıdır."
        return ParsedDocument(
            document=Document(id=id_, title=id_, short_name=id_, doc_type=DocType.YONETMELIK, layer=layer,
                              institution=inst, effective_date=eff, student_levels=levels),
            articles=[Article(id=f"{id_}:md1", document_id=id_, number="1", title="Sınav", text=text,
                              valid_from=eff, paragraphs=[Paragraph(number=1, text=text)])],
        )  # fmt: skip

    lisans = ["onlisans", "lisans"]
    return [
        doc("yok", 2, "YÖK", date(2010, 1, 1), lisans),
        doc("yokyeni", 2, "YÖK", date(2024, 1, 1), lisans),
        doc("firat", 3, "Fırat Üniversitesi", date(2024, 7, 8), lisans),
        doc("diger", 3, "Başka Üniversitesi", date(2015, 1, 1), lisans),
    ]


def test_university_scope_on_a_real_index() -> None:
    """Runs against qdrant's in-memory engine, so the filter itself is exercised."""
    from qdrant_client import QdrantClient

    from mevzuatai.index.pipeline import chunk_payload
    from mevzuatai.index.qdrant_store import QdrantVectorStore

    docs = _uni_docs()
    store = QdrantVectorStore.__new__(QdrantVectorStore)
    store.client = QdrantClient(":memory:")
    store.recreate("t", 2)
    pairs = [(c, d) for d in docs for c in chunk_document(d, "article")]
    enc = BM25SparseEncoder()
    store.upsert("t", [c.id for c, _ in pairs], [[1.0, 0.0]] * len(pairs),
                 enc.encode_documents([c.text for c, _ in pairs]),
                 [chunk_payload(c, d, False) for c, d in pairs])  # fmt: skip
    r = Retriever(RetrievalConfig(dense=False, rerank=False, citation_expansion=False), store,
                  ArticleRegistry(docs), collection="t")  # fmt: skip

    def found(**f: Any) -> set[str]:
        return {a.document.id for a in r.retrieve("ara sınav katkısı", f).articles}

    assert found() == {"yok", "yokyeni"}  # no university chosen: national documents only
    assert found(university="Fırat Üniversitesi") == {"yok", "yokyeni", "firat"}
    assert found(institutions=["Başka Üniversitesi"]) == {"diger"}
    # Entered in 2020: the 2024 university regulation still applies and is flagged, not hidden.
    old = {"university": "Fırat Üniversitesi", "ref_date": date(2020, 9, 1)}
    assert found(**old) == {"yok", "firat"}
    assert found(**old, include_newer=True) == {"yok", "yokyeni", "firat"}
    hit = next(a for a in r.retrieve("ara sınav", old).articles if a.document.id == "firat")
    assert hit.warnings == ["referans_tarihinden_sonra_degismis"]
    ranks = {a.document.id: a.norm_rank for a in r.retrieve("ara sınav", old).articles}
    assert ranks["yok"] < ranks["firat"]


def test_citation_expansion_stays_within_the_chosen_university() -> None:
    docs = _uni_docs()
    graph = InMemoryGraphStore()
    graph.add_edges(
        [Edge(source="yok:md1", target=f"{t}:md1", edge_type=EdgeType.ATIF_YAPAR, method="regex",
              confidence=1.0, raw="x") for t in ("firat", "diger")]
    )  # fmt: skip
    r = Retriever(RetrievalConfig(dense=False, rerank=False), FakeStore([], ["yok:md1"]),
                  ArticleRegistry(docs), graph=graph)  # fmt: skip
    got = [a.document.id for a in r.retrieve("x", {"university": "Fırat Üniversitesi"}).articles]
    assert got == ["yok", "firat"]
    assert [a.document.id for a in r.retrieve("x").articles] == ["yok"]


def test_quote_units_split_long_paragraphs_without_losing_meaning() -> None:
    from mevzuatai.retrieval.quotes import quote_units

    filler = "Bu açıklama yalnızca fıkrayı uzatmak için yazılmıştır ve kural içermez. " * 7
    clauses = "(6) Harf notları şöyle tanımlanır:\na) CC alan dersi başarmış sayılır.\nb) D notu devamsızlara verilir.\nc) " + filler  # fmt: skip
    leave = (
        "(1) " + "İzin bir ara verme durumudur ve birim onayıyla verilir. " * 8
        + "İzin en çok dört yarıyıldır. Ancak hastalıkta daha uzun olabilir."
    )  # fmt: skip
    a = Article(id="f:md1", document_id="f", number="1", text="x", paragraphs=[
        Paragraph(number=3, text="(3) Katkı % 40’tan az, % 60’tan fazla olamaz."),
        Paragraph(number=6, text=clauses), Paragraph(number=1, text=leave)])  # fmt: skip
    units = {(u.para, u.text) for u in quote_units(a)}
    assert ("3", "Katkı % 40’tan az, % 60’tan fazla olamaz.") in units
    assert ("6/b. b", "Harf notları şöyle tanımlanır: b) D notu devamsızlara verilir.") in units
    texts = [t for _, t in units]
    assert "İzin en çok dört yarıyıldır. Ancak hastalıkta daha uzun olabilir." in texts
    assert "İzin en çok dört yarıyıldır." not in texts  # never without its exception


def test_only_university_articles_get_rule_scores() -> None:
    class Rerank:
        name = "fake"

        def score(self, query: str, passages: Sequence[str]) -> list[float]:
            return [0.9 if "firat kuralıdır" in p and "\n(1)" not in p else 0.3 for p in passages]

    docs = _uni_docs()
    r = Retriever(RetrievalConfig(dense=False, citation_expansion=False),
                  FakeStore([], ["yok:md1", "firat:md1"]), ArticleRegistry(docs), reranker=Rerank())  # fmt: skip
    got = r.retrieve("x", {"university": "Fırat Üniversitesi"}).articles
    assert [(a.document.id, a.score, len(a.rules)) for a in got] == [
        ("firat", 0.9, 1),
        ("yok", 0.3, 0),
    ]
    assert got[0].rules[0][1].text == "Ara sınavın başarı notuna katkısı firat kuralıdır."


def test_sub_items_stay_with_their_clause() -> None:
    from mevzuatai.retrieval.quotes import quote_units

    text = "(1) Cezalar:\na) Kınama: gerektiren eylemler şunlardır:\n1) Yanlış bilgi vermek,\n2) Sınavda kopyaya teşebbüs etmek.\nb) Uzaklaştırma: " + "öğrenci bir süre derslere giremez, " * 14  # fmt: skip
    a = Article(id="k:md54", document_id="k", number="54", text="x",
                paragraphs=[Paragraph(number=1, text=text), Paragraph(number=2, text="(2) Mülga")])  # fmt: skip
    units = quote_units(a)
    assert [u.para for u in units] == ["1/b. a", "1/b. b"]
    assert units[0].text.endswith("2) Sınavda kopyaya teşebbüs etmek.")


def test_superseded_document_is_not_used_and_is_configured() -> None:
    from pathlib import Path

    import yaml

    registry = ArticleRegistry(_uni_docs())
    registry.superseded = {"firat"}
    assert registry.get("firat:md1") is None and registry.get("yok:md1") is not None
    registry.unpublished = set()  # refreshing the administrator's list does not bring it back
    assert registry.get("firat:md1") is None
    cfg = yaml.safe_load((Path(__file__).parents[1] / "config/sources.yaml").read_text("utf-8"))
    assert cfg["superseded"] == ["www-2025-2026-egitim-ogretim-yilinda-yuksekogretim-kur"]


def test_directive_for_one_subject_needs_that_subject_in_the_question() -> None:
    from mevzuatai.core.config import get_settings
    from mevzuatai.retrieval.factory import subject_documents

    registry = ArticleRegistry(_uni_docs())
    registry.only_about = {"firat": ["yandal", "çift anadal"]}
    assert registry.off_topic("Mezun olmak için ortalamam kaç olmalı?") == {"firat"}
    assert registry.off_topic("ÇİFT ANADAL için ortalamam kaç olmalı?") == set()
    assert len(subject_documents(get_settings())) == 4


def test_longer_student_phrase_replaces_the_shorter_one() -> None:
    between, within = "kurumlar arası", "kurum içi"
    s = SynonymExpander(
        {"yatay geçiş": [between, within], "başka üniversiteye yatay geçiş": [between]}
    )
    assert s.expand("Başka üniversiteye yatay geçiş nasıl?")[1] == [between]
    assert s.expand("Yatay geçiş nasıl?")[1] == [between, within]


def test_blank_forms_are_not_rules() -> None:
    from mevzuatai.retrieval.quotes import quote_units

    text = "(1) Bu Yönerge kabul tarihinden itibaren uygulanır. Adı Soyadı: Tarih: İmza: Stajımdan 3 gün önce vazgeçeceğimi taahhüt ederim."  # fmt: skip
    a = Article(id="s:md1", document_id="s", number="1", text="x",
                paragraphs=[Paragraph(number=1, text=text)])  # fmt: skip
    assert [u.text for u in quote_units(a)] == ["Bu Yönerge kabul tarihinden itibaren uygulanır."]
