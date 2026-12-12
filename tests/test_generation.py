import json
from collections.abc import Iterator, Sequence
from datetime import date
from typing import Any

from mevzuatai.core.interfaces import ChatMessage
from mevzuatai.core.models import Article, DocType, Document, Paragraph
from mevzuatai.generation.answer import (
    NOT_FOUND,
    AnswerService,
    GenerationConfig,
    render_citations,
    split_sentences,
)
from mevzuatai.generation.pii import mask_pii
from mevzuatai.retrieval.retriever import RetrievalResult, RetrievedArticle


def _ra(
    num: str, layer: int = 2, score: float = 3.0, doc_type: DocType = DocType.YONETMELIK, **kw: Any
) -> RetrievedArticle:
    doc = Document(id=f"d{layer}", title="Örnek", short_name="Örnek Yön." if layer == 2 else "2547 sayılı Kanun",
                   doc_type=doc_type, layer=layer, institution="YÖK")  # fmt: skip
    art = Article(id=f"d{layer}:md{num}", document_id=doc.id, number=num, title="Süre",
                  text=f"(1) Madde {num} metni. Azami süre yedi yıldır.",
                  paragraphs=[Paragraph(number=1, text=f"(1) Madde {num} metni. Azami süre yedi yıldır.")],
                  **kw)  # fmt: skip
    return RetrievedArticle(art, doc, score)


class FakeRetriever:
    def __init__(self, arts: list[RetrievedArticle], reranked: bool = True) -> None:
        self.arts, self.reranked = arts, reranked
        self.filters: dict[str, Any] | None = None

    def retrieve(self, q: str, filters: dict[str, Any] | None = None) -> RetrievalResult:
        self.filters = filters
        return RetrievalResult(q, q, list(self.arts), {"reranked": 8} if self.reranked else {})


class FakeLLM:
    name = "fake"

    def __init__(self, answer: str, judge: dict[str, Any] | None = None) -> None:
        self.answer, self.judge = answer, judge or {}
        self.calls: list[list[ChatMessage]] = []

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        self.calls.append(list(messages))
        return json.dumps(self.judge) if json_mode else self.answer

    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> Iterator[str]:
        yield from self.answer.split(" ")


def _svc(llm: FakeLLM, arts: list[RetrievedArticle] | None = None, **cfg: Any) -> AnswerService:
    arts = arts if arts is not None else [_ra("7"), _ra("44", layer=1, doc_type=DocType.KANUN)]
    return AnswerService(FakeRetriever(arts), llm, GenerationConfig(**cfg))  # type: ignore[arg-type]


def test_render_citations_and_unknown_tags() -> None:
    sources = [_ra("44", layer=1, doc_type=DocType.KANUN), _ra("7")]
    text, used = render_citations("Süre yedi yıldır [K1, f.c]. Ek bilgi [K2][K9].", sources)
    assert (
        text == "Süre yedi yıldır [2547 sayılı Kanun, md. 44/f. c]. Ek bilgi [Örnek Yön., md. 7]."
    )
    assert used == [1, 2]


def test_answer_is_cited_and_verified() -> None:
    llm = FakeLLM(
        "Lisans için azami süre yedi yıldır [K1]. Bu kural herkese uygulanır.",
        judge={"sonuclar": [{"no": 1, "destekleniyor": True}], "celiski": False},
    )
    a = _svc(llm).answer("Azami süre?")
    # sources are hierarchy-sorted: the law (layer 1) is K1
    assert a.answer == "Lisans için azami süre yedi yıldır [2547 sayılı Kanun, md. 44]."
    assert a.cited == ["d1:md44"]
    assert not a.not_found and a.confidence > 0.5
    assert any("desteklenmediği için çıkarıldı" in w for w in a.warnings)  # the uncited sentence
    assert "Kesin bilgi için öğrenci işleri" in a.disclaimer


def test_unsupported_sentence_removed_and_conflict_warning() -> None:
    llm = FakeLLM(
        "Süre yedi yıldır [K1]. Süre on yıldır [K2].",
        judge={"sonuclar": [{"no": 1, "destekleniyor": True}, {"no": 2, "destekleniyor": False}],
               "celiski": True, "celiski_aciklama": "Yönetmelik farklı süre öngörüyor."},
    )  # fmt: skip
    a = _svc(llm, verifier="llm").answer("Süre?")
    assert "on yıl" not in a.answer
    assert a.conflict and any("Çelişki" in w and "Üst norm" in w for w in a.warnings)


def test_hybrid_rule_verifier_and_advice_sentences() -> None:
    from mevzuatai.generation.answer import rule_supported

    src = "(1) Lisans programları azami yedi yıl içinde tamamlanır."
    assert rule_supported("Lisans programları en fazla yedi yılda tamamlanır [K1].", src)
    assert not rule_supported("Lisans programları en fazla on yılda tamamlanır [K1].", src)
    assert not rule_supported("Kısa [K1].", src)
    llm = FakeLLM(
        "Azami süre yedi yıldır [K1]. Kendi durumunuz için öğrenci işlerine danışın.",
        judge={"sonuclar": []},
    )
    a = _svc(llm).answer("Süre?")
    # the cited sentence passed the rule (no judge call needed), advice kept, nothing removed
    assert len(llm.calls) == 1
    assert a.answer.endswith("öğrenci işlerine danışın.") and not a.warnings


def test_not_found_paths() -> None:
    # 1) model says BULUNAMADI
    a = _svc(FakeLLM("BULUNAMADI")).answer("Yemekhane ücreti?")
    assert a.not_found and a.answer == NOT_FOUND and a.cited == []
    # 2) nothing retrieved -> LLM is not called
    llm = FakeLLM("x [K1].")
    a = _svc(llm, arts=[]).answer("?")
    assert a.not_found and llm.calls == []
    # 3) low reranker score -> not found without calling the LLM
    llm = FakeLLM("x [K1].")
    a = _svc(llm, arts=[_ra("1", score=-9.0)]).answer("?")
    assert a.not_found and llm.calls == []
    # 4) every sentence rejected by the verifier
    llm = FakeLLM("Uydurma [K1].", judge={"sonuclar": [{"no": 1, "destekleniyor": False}]})
    assert _svc(llm).answer("?").not_found


def test_profile_sets_reference_date_and_level_and_temporal_warning() -> None:
    arts = [_ra("7", valid_from=date(2020, 1, 1))]
    arts[0].warnings.append("referans_tarihinden_sonra_degismis")
    retr = FakeRetriever(arts)
    llm = FakeLLM("Süre yedi yıldır [K1].", judge={"sonuclar": [{"no": 1, "destekleniyor": True}]})
    a = AnswerService(retr, llm).answer("Süre?", profile={"entry_year": 2018, "level": "lisans"})  # type: ignore[arg-type]
    assert retr.filters == {"ref_date": date(2018, 9, 1), "student_level": "lisans"}
    assert any("giriş yılınızdan sonra değişmiş" in w for w in a.warnings)
    assert "giriş yılı: 2018" in llm.calls[0][1].content


def test_stream_emits_sources_tokens_and_final() -> None:
    llm = FakeLLM("Süre yedi yıldır [K1].", judge={"sonuclar": [{"no": 1, "destekleniyor": True}]})
    events = list(_svc(llm).stream("Süre?"))
    assert events[0]["type"] == "sources" and events[-1]["type"] == "final"
    assert any(e["type"] == "token" for e in events)
    assert events[-1]["answer"]["cited"]
    assert set(events[-1]["answer"]["timings"]) >= {"retrieval_ms", "generation_ms"}


def test_sentence_split_keeps_tags() -> None:
    assert split_sentences("A dır [K1]. B dır. [K2] C [K1][K2].") == [
        "A dır [K1].",
        "B dır. [K2]",
        "C [K1][K2].",
    ]


def test_pii_masking() -> None:
    t = "Adım Ayşe Yılmaz, öğrenci numaram 2021123456, TC 12345678901, mail a.b@uni.edu.tr, tel 0532 123 45 67"
    m = mask_pii(t)
    for leaked in ("Ayşe", "2021123456", "12345678901", "a.b@uni.edu.tr", "123 45 67"):
        assert leaked not in m
    assert mask_pii("2547 sayılı Kanunun 44 üncü maddesi") == "2547 sayılı Kanunun 44 üncü maddesi"
