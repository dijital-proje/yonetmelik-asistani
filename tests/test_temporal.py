from datetime import date

from mevzuatai.core.models import AmendmentNote, Article, Paragraph
from mevzuatai.retrieval.temporal import (
    ADDED,
    CHANGED,
    PARTLY,
    REPEALED,
    UNCHANGED,
    expiry_warning,
    point_in_time,
    transitional_dates,
)


def _note(kind: str, raw: str, d: date) -> AmendmentNote:
    return AmendmentNote(kind=kind, raw=raw, note_date=d)


def _article(
    paras: list[Paragraph], number: str = "8", notes: list[AmendmentNote] | None = None
) -> Article:
    return Article(
        id=f"d:md{number}",
        document_id="d",
        number=number,
        text="\n".join(p.text for p in paras),
        paragraphs=paras,
        amendments=notes or [],
    )


ADD = "(Ek fıkra:RG-21/12/2019-30985)"
CHG = "(Değişik:RG-28/2/2026-33182)"
PHRASE = "(Ek ibare:RG-28/2/2026-33182)"


def test_paragraph_states_relative_to_reference_date() -> None:
    a = _article(
        [
            Paragraph(
                number=1,
                text="(1) Sonuçlar (Ek ibare:RG-28/2/2026-33182) sıralanarak duyurulur.",
                amendments=[_note("ek", PHRASE, date(2026, 2, 28))],
            ),
            Paragraph(
                number=2,
                text=f"(2) {CHG} Asıl ve yedek aday belirlenir.",
                amendments=[_note("degisik", CHG, date(2026, 2, 28))],
            ),
            Paragraph(number=3, text="(3) Komisyon intibakı belirler."),
            Paragraph(
                number=4,
                text=f"(4) {ADD} Kayıt 15 gün içinde işlenir.",
                amendments=[_note("ek", ADD, date(2019, 12, 21))],
            ),
        ]
    )
    pit = point_in_time(a, date(2019, 9, 1))
    assert [p.status for p in pit.paragraphs] == [PARTLY, CHANGED, UNCHANGED, ADDED]
    assert pit.text is None  # f. 2's earlier wording is not published
    summary = pit.summary() or ""
    assert "f. 2 28/02/2026 tarihinde değiştirildi" in summary and "gösterilemez" in summary

    later = point_in_time(a, date(2026, 3, 1))
    assert not later.changed and later.text == a.text and later.summary() is None


def test_text_is_rebuilt_when_only_whole_paragraphs_were_added() -> None:
    a = _article(
        [
            Paragraph(number=1, text="(1) Azami süre yedi yıldır."),
            Paragraph(
                number=2,
                text=f"(2) {ADD} Ek süre verilebilir.",
                amendments=[_note("ek", ADD, date(2019, 12, 21))],
            ),
        ]
    )
    pit = point_in_time(a, date(2018, 9, 1))
    assert pit.text == "(1) Azami süre yedi yıldır."
    assert "sonradan eklenen fıkralar çıkarılarak" in (pit.summary() or "")
    assert pit.to_dict()["yeniden_kurulabilir"] is True


def test_repealed_paragraph_and_added_article() -> None:
    rep = "(Mülga:RG-2/5/2014-28988)"
    a = _article(
        [Paragraph(number=1, text=f"(1) {rep}", amendments=[_note("mulga", rep, date(2014, 5, 2))])]
    )
    assert point_in_time(a, date(2013, 1, 1)).paragraphs[0].status == REPEALED

    ek = "(Ek: 30/7/2026-7592/14 md.)"
    g = _article(
        [Paragraph(number=1, text="Af hükmü.")],
        number="G85",
        notes=[_note("ek", ek, date(2026, 7, 30))],
    )
    g.text = f"{ek} Af hükmü."
    pit = point_in_time(g, date(2019, 9, 1))
    assert pit.article.status == ADDED and pit.text is None
    assert "yoktu" in (pit.summary() or "")


AF = (
    "Öğrencilerden ilişiği kesilenler bu maddenin yürürlüğe girdiği tarihten itibaren dört ay içinde "
    "başvuruda bulunmaları şartıyla 2026-2027 eğitim öğretim yılında öğrenimlerine başlayabilirler."
)


def _g(text: str, enacted: date, number: str = "G85") -> Article:
    return Article(
        id=f"k:md{number}",
        document_id="k",
        number=number,
        text=text,
        amendments=[_note("ek", "(Ek: ...)", enacted)],
    )


def test_transitional_window_and_year_are_extracted() -> None:
    td = transitional_dates(_g(AF, date(2026, 7, 30)))
    assert td is not None
    assert td.deadlines == [date(2026, 11, 30)] and td.years == [(2026, 2027)]
    assert td.status(date(2026, 10, 1)) is None
    assert td.status(date(2026, 12, 27)) == "basvuru_suresi_doldu"
    assert td.status(date(2027, 9, 1)) == "suresi_doldu"
    assert "30/11/2026" in (expiry_warning(_g(AF, date(2026, 7, 30)), date(2026, 12, 27)) or "")


def test_other_date_forms() -> None:
    aylik = "Bu Kanunun yürürlüğe girdiği tarihten itibaren iki aylık başvuru süresi içerisinde başvuranlar."
    assert transitional_dates(_g(aylik, date(2008, 10, 22))).deadlines == [date(2008, 12, 22)]  # type: ignore[union-attr]
    kadar = "Süre 30/6/1984 tarihine kadar uzatılmıştır."
    assert transitional_dates(_g(kadar, date(1983, 8, 17))).deadlines == [date(1984, 6, 30)]  # type: ignore[union-attr]
    # "yılından başlamak üzere" opens a range; it is not the year a right is for.
    since = "1981-1982 eğitim-öğretim yılından başlamak üzere ilişiği kesilenlere iki sınav hakkı verilir."
    td = transitional_dates(_g(since, date(1995, 6, 7)))
    assert td is not None and td.years == [] and td.status(date(2026, 1, 1)) is None


def test_non_transitional_or_undated_articles_get_no_warning() -> None:
    plain = Article(id="k:md44", document_id="k", number="44", text=AF)
    assert transitional_dates(plain) is None and expiry_warning(plain, date(2030, 1, 1)) is None
    undated = _g(
        "Unvanı karşılığı kadrolarda görevli olmayanlar görevlerine devam eder.",
        date(1983, 1, 1),
        "G16",
    )
    assert expiry_warning(undated, date(2030, 1, 1)) is None
