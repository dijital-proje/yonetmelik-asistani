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
    # the rule check found the support in paragraph 1, so the citation names it
    assert a.answer == "Lisans için azami süre yedi yıldır [2547 sayılı Kanun, md. 44/f. 1]."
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
    # 3b) weakly related article (score 0.09): refused, a clear match is not
    llm = FakeLLM("Azami süre yedi yıldır [K1].")
    assert _svc(llm, arts=[_ra("1", score=0.09)]).answer("?").not_found and llm.calls == []
    assert _svc(llm, arts=[_ra("1", score=0.39)]).answer("?").not_found and llm.calls == []
    assert not _svc(llm, arts=[_ra("1", score=0.41)]).answer("?").not_found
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


class ScriptedLLM(FakeLLM):
    """Returns the given drafts in order (first draft, then the repair rewrite)."""

    def __init__(self, drafts: list[str], judge: dict[str, Any] | None = None) -> None:
        super().__init__(drafts[0], judge)
        self.drafts = list(drafts)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        self.calls.append(list(messages))
        if json_mode:
            return json.dumps(self.judge)
        return self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]


def _lettered_law() -> RetrievedArticle:
    doc = Document(id="k", title="Yükseköğretim Kanunu", short_name="2547 SK",
                   doc_type=DocType.KANUN, layer=1, institution="TBMM")  # fmt: skip
    paras = [
        Paragraph(number=1, label="a", text="a. Diploma ders kredileri tamamlanınca verilir."),
        Paragraph(number=2, label="c", text="c. Dört yıllık lisans programları azami yedi yılda tamamlanır."),
    ]  # fmt: skip
    art = Article(id="k:md44", document_id="k", number="44", title="Diploma",
                  text="\n".join(p.text for p in paras), paragraphs=paras)  # fmt: skip
    return RetrievedArticle(art, doc, 3.0)


def _foundation_rule() -> RetrievedArticle:
    doc = Document(id="v", title="Vakıf Usul ve Esasları", short_name="Vakıf UE",
                   doc_type=DocType.USUL_ESAS, layer=2, institution="YÖK")  # fmt: skip
    text = "Öğrenim süresi altı yıl olan lisans programları için on iki yarıyıl."
    art = Article(id="v:md3", document_id="v", number="3", title="Tanımlar", text=text,
                  paragraphs=[Paragraph(number=1, text=text)])  # fmt: skip
    return RetrievedArticle(art, doc, 2.0)


def test_repair_regenerates_without_the_misused_source() -> None:
    llm = ScriptedLLM(
        [
            "Dört yıllık lisans programı en fazla on iki yarıyılda bitirilir [K2, f.1].",
            "Dört yıllık lisans programları azami yedi yılda tamamlanır [K1, f.1].",
        ]
    )
    arts = [_lettered_law(), _foundation_rule()]
    a = _svc(llm, arts, verifier="rule").answer("Kaç yılda bitirmeliyim?")
    assert a.answer == (
        "Dört yıllık lisans programları azami yedi yılda tamamlanır [2547 SK, md. 44/f. c]."
    )
    assert any("yeniden üretildi" in w for w in a.warnings)
    assert a.sentences[0].para == "c" and a.cited == ["k:md44"]
    # the rewrite was asked without the source the rejected claim came from ...
    retry_prompt = llm.calls[-1][-1].content
    assert "on iki yarıyıl" not in retry_prompt and "azami yedi" in retry_prompt
    # ... and the answer's sources are renumbered to that reduced list
    assert [x["article_id"] for x in a.sources] == ["k:md44"]


def test_repair_kept_only_if_better_and_dangling_sentence_dropped() -> None:
    bad = (
        "Dört yıllık lisans programı en fazla on iki yılda bitirilir [K1, f.1]. "
        "Bu süre içinde programı tamamlamanız zorunludur [K1, f.1]. "
        "Dört yıllık lisans programları azami yedi yılda tamamlanır [K1]."
    )
    judge = {"sonuclar": [{"no": 1, "destekleniyor": False}, {"no": 2, "destekleniyor": True}]}
    llm = ScriptedLLM([bad, bad], judge=judge)  # the rewrite is no better: draft is kept
    a = _svc(llm, [_lettered_law()]).answer("Kaç yılda bitirmeliyim?")
    assert a.answer == (
        "Dört yıllık lisans programları azami yedi yılda tamamlanır [2547 SK, md. 44/f. c]."
    )
    assert [s.reason for s in a.sentences][:2] == ["", "dayandığı cümle çıkarıldı"]
    assert not any("yeniden üretildi" in w for w in a.warnings)
    assert any("2 cümle" in w for w in a.warnings)


def test_only_advice_left_is_not_found() -> None:
    llm = ScriptedLLM(
        ["Süre on yıldır [K1]. Ayrıntı için öğrenci işlerine danışabilirsiniz [K1]."],
        judge={"sonuclar": [{"no": 1, "destekleniyor": False}, {"no": 2, "destekleniyor": True}]},
    )
    a = _svc(llm).answer("Süre?")
    assert a.not_found and a.answer == NOT_FOUND


def test_advice_and_unknown_paragraph_tags_are_dropped() -> None:
    llm = FakeLLM(
        "Dört yıllık lisans programları azami yedi yılda tamamlanır [K1]. "
        "Kendi durumunuz için ilgili birime danışabilirsiniz [K1, f.3].",
        judge={"sonuclar": [{"no": 1, "destekleniyor": True}]},
    )
    a = _svc(llm, [_lettered_law()]).answer("Kaç yılda bitirmeliyim?")
    assert a.answer == (
        "Dört yıllık lisans programları azami yedi yılda tamamlanır [2547 SK, md. 44/f. c]. "
        "Kendi durumunuz için ilgili birime danışabilirsiniz [2547 SK, md. 44]."
    )


def test_repair_disabled() -> None:
    llm = ScriptedLLM(["Süre on yıldır [K1].", "Süre yedi yıldır [K1]."])
    a = _svc(llm, verifier="rule", repair=False).answer("Süre?")
    assert a.not_found and len(llm.calls) == 1


def test_search_is_widened_when_the_chosen_level_hides_the_answer() -> None:
    hit = _ra("20", score=0.9)
    hit.document.student_levels = ["lisansustu"]

    class Retr:
        def __init__(self) -> None:
            self.seen: list[dict[str, Any]] = []

        def retrieve(self, q: str, filters: dict[str, Any] | None = None) -> RetrievalResult:
            f = dict(filters or {})
            self.seen.append(f)
            arts = [_ra("1", score=0.01)] if f.get("student_level") else [hit]
            return RetrievalResult(q, q, arts, {"reranked": 1})

    profile = {"level": "lisans", "entry_year": 2022}
    uni = {"university": "Fırat Üniversitesi"}
    for mode in ("answer", "stream"):
        retr, llm = Retr(), FakeLLM("Azami süre yedi yıldır [K1].")
        svc = AnswerService(retr, llm)  # type: ignore[arg-type]
        if mode == "answer":
            a = svc.answer("Süre?", uni, profile).to_dict()
            prompt = llm.calls[0][1].content
            assert "program türü" not in prompt and "giriş yılı: 2022" in prompt
        else:
            a = list(svc.stream("Süre?", uni, profile))[-1]["answer"]
        assert not a["not_found"]
        assert any(
            "lisans) için hüküm bulunamadı" in w and "lisansüstü" in w for w in a["warnings"]
        )
        assert len(retr.seen) == 2
        assert retr.seen[1] == {**uni, "ref_date": date(2022, 9, 1), "include_newer": True}
    # Nothing anywhere: still refused, and a question without a profile is searched only once.
    low = FakeRetriever([_ra("1", score=0.01)])
    assert AnswerService(low, FakeLLM("x")).answer("?", None, profile).not_found  # type: ignore[arg-type]


def _midterm() -> RetrievedArticle:
    r = _ra("25", score=0.9)
    r.article.paragraphs = [
        Paragraph(number=1, text="(1) Her ders için en az bir ara sınav yapılır."),
        Paragraph(number=3, text="(3) Ara sınavların başarı notuna katkısı % 40’tan az, % 60’tan fazla olamaz."),
    ]  # fmt: skip
    r.article.text = "\n".join(p.text for p in r.article.paragraphs)
    return r


def test_half_told_range_is_replaced_by_the_rule_itself() -> None:
    # Seen on 2026-12-26 with qwen2.5:7b.
    llm = FakeLLM("Ara sınav notunun bir dersin ortalamasına etkisi %40 ile sınırlıdır [K1, f.3].")
    a = _svc(llm, arts=[_midterm()]).answer("vize kaçı alınır")
    assert a.answer == (
        "Ara sınavların başarı notuna katkısı % 40’tan az, % 60’tan fazla olamaz [Örnek Yön., md. 25/f. 3]."
    )
    assert a.sources[0]["cited_text"] == _midterm().article.paragraphs[1].text
    # Both bounds told, or a number that is no bound: the sentence stays.
    for text in (
        "Katkısı %40 ile %60 arasında olabilir",
        "Her ders için en az 1 ara sınav yapılır",
    ):
        llm = FakeLLM(f"{text} [K1].", judge={"sonuclar": [{"no": 1, "destekleniyor": True}]})
        assert _svc(llm, arts=[_midterm()]).answer("?").answer.startswith(text)


def test_sentence_leaning_on_a_removed_one_is_removed_too() -> None:
    llm = FakeLLM(
        "Lisans için 300 kredi gerekir [K1]. Sanatta yeterlik programı için de aynı kredi miktarı geçerlidir [K1].",
        judge={"sonuclar": [{"no": 1, "destekleniyor": False}, {"no": 2, "destekleniyor": True}]},
    )  # fmt: skip
    assert _svc(llm, arts=[_ra("24", score=0.9)], repair=False).answer("Kaç kredi?").not_found


def test_official_term_is_explained_to_the_model() -> None:
    class Retr(FakeRetriever):
        def retrieve(self, q: str, filters: dict[str, Any] | None = None) -> RetrievalResult:
            res = super().retrieve(q, filters)
            res.debug["official_terms"] = {"vize": "ara sınav"}
            return res

    llm = FakeLLM("Her ders için en az bir ara sınav yapılır [K1].")
    AnswerService(Retr([_midterm()]), llm).answer("vize sayısı?")  # type: ignore[arg-type]
    assert "SORU: vize sayısı? (vize = ara sınav)" in llm.calls[0][1].content


def _rule_hit(
    score: float, rules: list[tuple[float, str, str]], layer: int = 3
) -> RetrievedArticle:
    from mevzuatai.retrieval.quotes import QuoteUnit

    r = _ra("33", layer=layer, score=score)
    r.document.short_name = "Fırat Yön."
    r.rules = [(s, QuoteUnit(p, t)) for s, p, t in rules]
    return r


def test_matching_university_rule_is_quoted_without_the_model() -> None:
    last = "Tekrarlanan derste öğrencinin aldığı en son not geçerlidir."
    hit = _rule_hit(0.98, [(0.98, "1", last), (0.2, "2", "Başka kural.")])
    hit.warnings.append("referans_tarihinden_sonra_degismis")
    noise = _ra("40", layer=1, score=0.45, doc_type=DocType.KANUN)
    llm = FakeLLM("Not değişmez [K1].")
    a = _svc(llm, arts=[noise, hit]).answer("Dersi tekrar alırsam?", profile={"entry_year": 2020})
    assert a.answer == f"Yönetmelikteki kural: “{last}” [Fırat Yön., md. 33/f. 1]"
    assert llm.calls == [] and a.cited == ["d3:md33"] and not a.not_found
    assert [s["article_id"] for s in a.sources] == ["d3:md33"]  # the weak national hit is dropped
    assert a.sources[0]["cited_text"] == last and "giriş yılınızdan sonra" in a.warnings[0]
    events = list(_svc(llm, arts=[noise, hit]).stream("Dersi tekrar alırsam?"))
    assert [e["type"] for e in events] == ["sources", "final"]
    assert last in events[-1]["answer"]["answer"]
    # Two equally relevant rules are both quoted; at most two.
    two = _rule_hit(0.99, [(0.99, "3", "Sıfır alır."), (0.98, "1", "Soruşturma açılır."), (0.97, "2", "X.")])  # fmt: skip
    got = _svc(llm, arts=[two]).answer("Kopya?").answer
    assert "Sıfır alır." in got and "Soruşturma açılır." in got and "X." not in got


def test_rule_is_not_quoted_when_unsure_or_when_national_law_fits_better() -> None:
    ok = "Azami süre yedi yıldır [K1]."
    for arts in (
        [_rule_hit(0.45, [(0.45, "1", "Zayıf kural.")])],
        [_rule_hit(0.6, [(0.6, "1", "Kural.")]), _ra("44", layer=1, score=0.95, doc_type=DocType.KANUN)],
    ):  # fmt: skip
        llm = FakeLLM(ok, judge={"sonuclar": [{"no": 1, "destekleniyor": True}]})
        assert "Yönetmelikteki kural" not in _svc(llm, arts=arts).answer("?").answer
        assert llm.calls


def test_own_reference_is_ignored_by_the_number_check_but_others_are_not() -> None:
    from mevzuatai.generation.answer import without_own_reference

    art = _ra("12").article
    assert "12" not in without_own_reference("Md. 12, f.1 uyarınca 240 kredi gerekir.", art, "1")
    assert "12" not in without_own_reference("12. maddesine göre 240 kredi gerekir.", art, "1")
    assert "240" in without_own_reference("Md. 12, f.1 uyarınca 240 kredi gerekir.", art, "1")
    assert "13" in without_own_reference("Md. 13 uyarınca 240 kredi gerekir.", art, "1")
    assert "12 kredi" in without_own_reference("En az 12 kredi gerekir.", art, "1")


def test_repeated_sentence_is_said_once() -> None:
    svc = _svc(FakeLLM("x"))
    checks, _ = svc._check("Süre yedi yıldır [K1]. Süre yedi yıldır [K1, f.1].", [_ra("44")])
    assert len(checks) == 1


def test_amount_question_gets_the_rule_with_the_amount() -> None:
    missed, share = "Girilmeyen ara sınav notu sıfır sayılır.", "Katkısı % 40’tan az, % 60’tan fazla olamaz."  # fmt: skip
    svc = _svc(FakeLLM("x"), arts=[_rule_hit(0.97, [(0.97, "4", missed), (0.7, "3", share)])])
    answer = svc.answer("vize notunun kaçı alınır").answer
    assert answer.index(share) < answer.index(missed)
    assert share not in svc.answer("Vizeye girmezsem ne olur?").answer  # no amount asked
    # "bir defa" is an amount: nothing to add. "ön lisans" is not.
    once = _rule_hit(0.99, [(0.99, "2", "Ön lisansta bir defa yapılır."), (0.7, "3", "On gün.")])
    assert "On gün" not in _svc(FakeLLM("x"), arts=[once]).answer("Kaç kez yapılır?").answer
    vague = _rule_hit(0.99, [(0.99, "2", "Ön lisansta yapılır."), (0.7, "3", "On gün.")])
    assert "On gün" in _svc(FakeLLM("x"), arts=[vague]).answer("Kaç gün sürer?").answer


def test_list_question_gets_the_rules_together_in_order() -> None:
    from mevzuatai.core.models import Paragraph

    hit = _rule_hit(0.97, [(0.97, "3", "Not yükseltmek isteyen."), (0.8, "2", "FF alan."), (0.1, "5", "Mazeret yok.")])  # fmt: skip
    hit.article.paragraphs = [Paragraph(number=n, text="x") for n in (1, 2, 3, 4, 5)]
    svc = _svc(FakeLLM("x"), arts=[hit])
    a = svc.answer("Büte kimler girebilir?").answer
    assert a.index("FF alan") < a.index("Not yükseltmek") and "Mazeret yok" not in a
    assert "FF alan" not in svc.answer("DD ile büte girebilir miyim?").answer


def test_model_picks_the_national_rule_and_the_rule_itself_is_shown() -> None:
    tezli, tezsiz = "Tezli program en çok altı yarıyıldır.", "Tezsiz program en çok üç yarıyıldır."
    nat = _rule_hit(0.9, [(0.985, "2", tezsiz), (0.98, "1", tezli)], layer=1)
    llm = FakeLLM("x", judge={"secim": [2]})
    a = _svc(llm, arts=[nat]).answer("Tezli kaç dönem?")
    assert a.answer.startswith(f"Mevzuattaki kural: “{tezli}”") and tezsiz not in a.answer
    assert len(llm.calls) == 1 and a.retrieval_debug["rule_choice"]["secim"] == [2]
    llm = FakeLLM("x", judge={"secim": [2]})
    list(_svc(llm, arts=[nat]).stream("Tezli kaç dönem?"))
    assert len(llm.calls) == 1  # chosen once, not again for the final answer
    # Nothing picked, or nonsense, and no rule scored high: the model writes the answer as before.
    nat = _rule_hit(0.7, [(0.7, "2", tezsiz), (0.6, "1", tezli)], layer=1)
    for judge in ({"secim": []}, {"secim": ["a"]}, {"secim": [9]}, {}):
        llm = FakeLLM("BULUNAMADI", judge=judge)
        assert _svc(llm, arts=[nat]).answer("Tezli kaç dönem?").not_found and len(llm.calls) == 2
    # A fitting university rule needs no choice.
    uni = _rule_hit(0.93, [(0.93, "1", "Üniversitedeki kural budur.")])
    uni.article.id = "uni:md11"
    llm = FakeLLM("x")
    assert "Üniversitedeki" in _svc(llm, arts=[nat, uni]).answer("Süre?").answer
    assert llm.calls == []


def test_candidates_join_clauses_and_leave_out_unquotable_rules() -> None:
    from mevzuatai.core.models import Paragraph

    hit = _rule_hit(0.9, [(0.99, "1/b. a", "Belgeler: a) Form."), (0.9, "1/b. b", "Belgeler: b) Kimlik."),
                          (0.8, "2", "Uzun. " * 300), (0.7, "3", "Şunlardır:"), (0.1, "4", "İlgisiz.")], layer=1)  # fmt: skip
    hit.article.paragraphs = [Paragraph(number=1, text="(1) Belgeler:\na) Form.\nb) Kimlik.")]
    svc = _svc(FakeLLM("x"), arts=[hit])
    got = svc._candidates([(hit, s, u) for s, u in hit.rules])
    assert [(u.para, u.text) for _, _, u in got] == [("1", "Belgeler: a) Form. b) Kimlik.")]


def test_choice_is_settled_between_model_and_reranker() -> None:
    from mevzuatai.generation.answer import settle_choice

    assert settle_choice([2], [0.972, 0.968]) == [2]  # practically tied: the model decides
    assert settle_choice([2], [0.994, 0.981]) == [1]  # clearly weaker pick
    assert settle_choice([3, 1], [0.99, 0.9, 0.5]) == [1, 3]
    assert settle_choice([], [0.98, 0.5]) == [1]
    assert settle_choice([], [0.8, 0.5]) == [] and settle_choice([2], [0.63, 0.3]) == []
    assert settle_choice([2], [1.0, 1.0]) == [2]


def test_temporary_article_and_university_say() -> None:
    old = _rule_hit(0.95, [(0.95, "1", "Beş ay içinde başvurulur.")], layer=1)
    old.article.number = "G68"
    llm = FakeLLM("Metin [K1].", judge={"secim": [1]})
    assert "geçici" in _svc(llm, arts=[old]).answer("Af var mı?").warnings[0]
    # The university's article is relevant but no single rule fits: no national quote over it.
    uni = _rule_hit(0.7, [(0.3, "1", "Üniversite kuralı.")])
    uni.article.id = "uni:md11"
    assert "kural:" not in _svc(llm, arts=[old, uni]).answer("Süre?").answer


def test_amount_question_never_quotes_a_rule_without_the_amount() -> None:
    makeup = _rule_hit(0.7, [(0.7, "4", "Ara sınav notu, bütünleme sınavında da geçerlidir.")])
    makeup.article.id = "firat:md28"
    share = "Ara sınavların katkısı % 40’tan az, % 60’tan fazla olamaz."
    q = "vize notu o dersin notunu yüzden kaç etkiler"
    llm = FakeLLM("Katkısı % 40’tan az olamaz [K1].")
    near = _rule_hit(0.6, [(0.6, "3", share)])
    assert (
        _svc(llm, arts=[makeup, near])
        .answer(q)
        .answer.startswith(f"Yönetmelikteki kural: “{share}”")
    )
    llm.calls.clear()  # it was asked for its pick, which was no use
    weak = _rule_hit(0.5, [(0.3, "3", share)])
    _svc(llm, arts=[makeup, weak]).answer(q)
    assert llm.calls  # nothing fits closely enough: the model reads both articles


def _senate(
    score: float, rules: list[tuple[float, str, str]], number: str = "4"
) -> RetrievedArticle:
    r = _rule_hit(score, rules)
    r.document.id, r.article.id, r.article.number = "senato", f"senato:md{number}", number
    r.document.doc_type, r.document.short_name = DocType.USUL_ESAS, "Senato Esasları"
    return r


def test_abbreviated_limit_is_shown_with_its_value() -> None:
    from types import SimpleNamespace

    from mevzuatai.core.models import Paragraph

    fail = "100 puan üzerinden YSAS’ın altında not alan öğrenciler başarısız sayılırlar."
    rule = _senate(0.97, [(0.97, "4", fail), (0.86, "2", "Katkısı % 40’dan az, % 60’dan fazla olamaz.")])  # fmt: skip
    limits = _senate(0.0, [], "22").article
    limits.paragraphs = [Paragraph(number=7, text="(7) Tüm birimlerde, Alt Sınırı (HBAS)=50 ve Yarıyıl Sonu Sınav Alt Sınırı (YSAS)=50 olarak belirlenmiştir.")]  # fmt: skip
    svc = _svc(FakeLLM("x"), arts=[rule])
    doc = SimpleNamespace(articles=[rule.article, limits])
    svc.retriever.registry = SimpleNamespace(documents={"senato": doc})  # type: ignore[assignment]
    a = svc.answer("dersi geçebilmek için finalden en az kaç almam gerekiyor").answer
    assert (
        fail in a
        and "“… Yarıyıl Sonu Sınav Alt Sınırı (YSAS)=50 …” [Senato Esasları, md. 22/f. 7]" in a
    )
    assert "% 40" not in a


def test_regulation_is_shown_when_the_senate_rules_only_refer_back_to_it() -> None:
    senate = _senate(0.6, [(0.6, "3", "Yönetmelikte belirlenen şartı sağlayanlar en fazla üç ders alır.")])  # fmt: skip
    reg = _rule_hit(0.56, [(0.56, "6", "GNO’su 3,00 olan öğrenci üst yarıyıldan ders alabilir.")])
    q = "Üst dönemden ders için ortalamam kaç olmalı?"
    answer = _svc(FakeLLM("x"), arts=[senate, reg]).answer(q).answer
    assert "3,00" in answer and "belirlenen şartı" not in answer
    reg.rules = [(0.3, reg.rules[0][1])]  # clearly weaker: the Senate rule stays
    assert "belirlenen şartı" in _svc(FakeLLM("x"), arts=[senate, reg]).answer(q).answer


def test_two_documents_with_different_deadlines_are_both_shown() -> None:
    reg = _rule_hit(0.91, [(0.91, "1", "Muafiyet için en geç bir ay içinde başvurulur.")])
    other = _senate(0.77, [(0.77, "1", "Muafiyet için en geç 2 (iki) hafta içinde başvurulur.")])
    svc = _svc(FakeLLM("x"), arts=[reg, other])
    a = svc.answer("Muafiyet için ne kadar sürede başvurmalıyım?")
    assert "bir ay" in a.answer and "2 (iki) hafta" in a.answer
    assert any("kısa olan" in w for w in a.warnings)
    a = svc.answer("Muafiyet için kime başvurmalıyım?")  # not about time
    assert "hafta" not in a.answer and not a.warnings


def test_rule_replaces_a_written_answer_that_could_not_be_verified() -> None:
    rule = "Ücretini ödemeyen öğrenci derslere devam edemez."
    local = _rule_hit(0.51, [(0.51, "3", rule)])
    national = _ra("7", layer=1, score=0.7, doc_type=DocType.KANUN)  # too close to quote at once
    llm = FakeLLM("Öğrenci 45 gün hapis yatar [K1].")
    a = _svc(llm, arts=[national, local], verifier="rule").answer("Ücreti ödemezsem?")
    assert llm.calls and rule in a.answer and not a.not_found
    local.rules = [(0.3, local.rules[0][1])]
    a = _svc(llm, arts=[national, local], verifier="rule").answer("Ücreti ödemezsem?")
    assert a.not_found


def test_application_conditions_come_first_when_asked() -> None:
    hit = _rule_hit(0.99, [(0.99, "8", "Mezun olabilmesi için ortalama 70 olmalıdır."), (0.98, "6", "Başvurabilmesi için ortalama 2.72 olmalıdır.")])  # fmt: skip
    a = _svc(FakeLLM("x"), arts=[hit]).answer("Başvurmak için ortalamam kaç olmalı?").answer
    assert a.index("2.72") < a.index("Mezun")


def test_sentences_in_another_script_are_dropped() -> None:
    raw = "Mazeretsiz girilmeyen sınav sıfır sayılır [K1]. Sonraki dönem için的学习中 ücret [K1]."
    sentences, _ = _svc(FakeLLM("x"))._check(raw, [_ra("33")])
    assert [s.text for s in sentences] == ["Mazeretsiz girilmeyen sınav sıfır sayılır [K1]."]


def test_directive_on_the_subject_is_shown_next_to_the_regulation() -> None:
    directive = _senate(0.92, [(0.92, "4", "Yakınının ölümü hâlinde mazeret sınavı verilir.")])
    directive.document.doc_type = DocType.YONERGE
    reg = _rule_hit(0.9, [(0.9, "2", "Mazeret sınavı bir defa yapılır.")])
    a = _svc(FakeLLM("x"), arts=[directive, reg]).answer("Dedem öldü, mazeret sınavı var mı?")
    assert "ölümü" in a.answer and "bir defa" in a.answer and not a.warnings


def test_model_is_asked_when_the_best_university_rule_is_not_sure() -> None:
    general = "Mazeretli öğrenciye mazeret sınavı açılır."
    exact = "Mezuniyet sınavı için mazeret sınavı yapılmaz."
    q = "Mezuniyet sınavına giremezsem mazeret sınavı açılır mı?"
    hit = _rule_hit(0.83, [(0.83, "1", general), (0.81, "2", exact), (0.4, "3", "Uzak bir kural.")])
    a = _svc(FakeLLM("x", judge={"secim": [2]}), arts=[hit]).answer(q).answer
    assert exact in a and general not in a
    a = (
        _svc(FakeLLM("x", judge={"secim": [3]}), arts=[hit]).answer(q).answer
    )  # clearly weaker: ignored
    assert general in a
    hit.rules[0] = (0.95, hit.rules[0][1])  # sure: not asked
    llm = FakeLLM("x", judge={"secim": [2]})
    assert general in _svc(llm, arts=[hit]).answer(q).answer and llm.calls == []
