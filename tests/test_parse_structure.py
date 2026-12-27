from datetime import date

from mevzuatai.core.models import DocType, display_article_number
from mevzuatai.parse.pipeline import make_short_name, parse_tr_date, student_levels_for
from mevzuatai.parse.structure import (
    fallback_sections,
    parse_articles,
    parse_items,
    parse_notes,
    strip_notes,
)
from mevzuatai.parse.units import Unit, units_from_html


def U(*texts: str) -> list[Unit]:
    return [Unit(text=t) for t in texts]


REGULATION = U(
    "ÖRNEK YÖNETMELİK",
    "BİRİNCİ BÖLÜM",
    "Amaç, Kapsam ve Tanımlar",
    "Amaç",
    "MADDE 1 – (1) Bu Yönetmeliğin amacı örnektir.",
    "Tanımlar",
    "MADDE 2 – (1) Bu Yönetmelikte geçen;",
    "a) AKTS: Avrupa Kredi Transfer Sistemini,",
    "b) (Ek:RG-15/1/2026-33138) Senato: Üniversite senatosunu,",
    "ifade eder.",
    "İKİNCİ BÖLÜM",
    "Esaslar",
    "Kayıt silme",
    "MADDE 3 – (Değişik:RG-14/4/2020-31099) (1) Öğrencinin kaydı silinir:",
    "a) Kendi isteği ile,",
    "1) dilekçe ile,",
    "2) e-Devlet üzerinden,",
    "(2) Kaydı silinen öğrenciye belge verilir.",
    "MADDE 4 – (Mülga:RG-10/6/2020-31151)",
    "Geçiş hükmü",
    "GEÇİCİ MADDE 1 – (1) Bu Yönetmelik öncesi kayıtlılar eski hükümlere tabidir.",
    "EK MADDE 1 – (Ek:RG-1/1/2022-31700) (1) Ek hüküm.",
    "MADDE 5/A – (1) Ara madde.",
    "Yürürlük",
    "MADDE 6 – (1) Bu Yönetmelik yayımı tarihinde yürürlüğe girer.",
    "Yönetmeliğin Yayımlandığı Resmî Gazete",
    "Tarihi Sayısı",
)


def test_regulation_structure() -> None:
    arts, warnings = parse_articles(REGULATION, "doc")
    assert [a.number for a in arts] == ["1", "2", "3", "4", "G1", "E1", "5/A", "6"]
    assert not warnings
    a1, a2, a3, a4 = arts[:4]
    assert a1.title == "Amaç"
    assert a1.section == "BİRİNCİ BÖLÜM – Amaç, Kapsam ve Tanımlar"
    assert arts[2].section == "İKİNCİ BÖLÜM – Esaslar"
    # clauses and the trailing continuation line stay in paragraph 1
    assert len(a2.paragraphs) == 1
    assert [c.label for c in a2.paragraphs[0].clauses] == ["a", "b"]
    assert a2.paragraphs[0].text.endswith("ifade eder.")
    assert a2.valid_from == date(2026, 1, 15)
    # sub-clauses, article-level note, second paragraph
    assert a3.title == "Kayıt silme"
    assert [p.number for p in a3.paragraphs] == [1, 2]
    assert [s.label for s in a3.paragraphs[0].clauses[0].sub_clauses] == ["1", "2"]
    assert a3.amendments[0].kind == "degisik"
    assert a3.valid_from == date(2020, 4, 14)
    # repealed article
    assert a4.repealed and a4.valid_to == date(2020, 6, 10)
    assert arts[4].title == "Geçiş hükmü"
    assert arts[-1].title == "Yürürlük"
    # amendment table after the body is ignored
    assert "Tarihi Sayısı" not in arts[-1].text


LAW = U(
    "Amaç:",
    "Madde 1 – Bu kanunun amacı yükseköğretimi düzenlemektir.",
    "Tanımlar:",
    "Madde 3 – (Değişik: 17/8/1983 - 2880/1 md.)",
    "Bu Kanunda geçen terimler:",
    "a) Yükseköğretim: Ortaöğretime dayalı eğitimdir.",
    "m) Öğretim üyeleri:",
    "(1) Profesör: En yüksek unvan.",
    "(2) Doçent: İkinci unvan.",
    "Madde 44 – (Değişik: 13/2/2011-6111/171 md.)",
    "a. Öğrenciler diploma alır.",
    "c. (Değişik: 19/11/2014-6569/28 md.) Azami süre dört yıldır.",
    "Bu süre sonunda kayıt silinir.",
    "Ek Madde 2 – (Ek: 17/8/1983 - 2880/32 md.) Vakıflar meslek yüksekokulu kurabilir.",
    "Geçici Madde 30 – Birinci geçici 30.",
    "Geçici Madde 30 – (Ek: 10/12/1988 – 3511/3 md.) İkinci geçici 30.",
    "Madde 68 – Bu kanunu Bakanlar Kurulu yürütür.",
    "4/11/1981 TARİHLİ 2547 SAYILI ANA KANUNA İŞLENEMEYEN HÜKÜMLER",
    "1) 14/4/1982 Tarihli ve 2653 Sayılı Kanunun geçici maddeleri.",
    "Geçici Madde 1 – Açılmış davalar geçerlidir.",
    "Geçici Madde – Beş yıl süre ile ihale yapılmaz.",
)


def test_law_structure() -> None:
    arts, warnings = parse_articles(LAW, "kanun")
    nums = [a.number for a in arts]
    assert nums == ["1", "3", "44", "E2", "G30", "G30", "68", "X2653-G1", "X2653-G0.1"]
    assert arts[5].id == "kanun:mdG30~2"
    assert any("G30" in w for w in warnings)
    a3 = arts[1]
    assert a3.title == "Tanımlar"
    # unnumbered law paragraphs get implicit numbers; "(1)" under a clause is a sub-clause
    assert a3.paragraphs[0].explicit is False
    assert len(a3.paragraphs) == 1
    assert [c.label for c in a3.paragraphs[0].clauses] == ["a", "m"]
    assert [s.label for s in a3.paragraphs[0].clauses[1].sub_clauses] == ["1", "2"]
    a44 = arts[2]
    assert [p.label for p in a44.paragraphs] == ["a", "c", "c"]
    assert a44.amendments and a44.amendments[0].note_date == date(2011, 2, 13)
    assert display_article_number("X2653-G1") == "2653 s. Kanun geçici 1"
    assert arts[-1].section and "2653" in arts[-1].section


def test_dot_separator_and_numbered_sections() -> None:
    arts, _ = parse_articles(
        U("BÖLÜM 1", "Genel", "Amaç", "MADDE 1. Amaç budur.", "MADDE 2 . Kapsam budur."), "d"
    )
    assert [a.number for a in arts] == ["1", "2"]
    assert arts[0].title == "Amaç"


def test_inline_references_are_not_headers() -> None:
    arts, _ = parse_articles(
        U(
            "MADDE 1 – (1) Bu Yönetmelik 2547 sayılı Kanunun 44 üncü maddesine dayanır.",
            "(2) Bu maddenin uygulanmasında madde 5 – hükmü saklıdır.",
        ),
        "d",
    )
    assert len(arts) == 1 and len(arts[0].paragraphs) == 2


def test_item_style_document() -> None:
    items = parse_items(
        U(
            "YURTDIŞINDAN ÖĞRENCİ KABULÜNE İLİŞKİN ESASLAR",
            "A- Genel İlkeler:",
            "1) Kontenjanlar YÖK tarafından belirlenir.",
            "2) a) Üniversiteler öneri sunar.",
            "b) Kurul karar verir.",
            "B- Başvuracak Adaylar:",
            "1. Lise son sınıfta olanlar başvurabilir.",
        ),
        "d",
    )
    assert [a.number for a in items] == ["A-1", "A-2", "B-1"]
    assert items[2].title == "B- Başvuracak Adaylar:"


def test_fallback_sections_for_faq() -> None:
    secs = fallback_sections(
        U(
            "Kayıt dondurma nasıl yapılır?",
            "Öğrenci işlerine dilekçe verilir.",
            "Harç iadesi var mı?",
            "Hayır.",
        ),
        "sss",
    )
    assert [s.number for s in secs] == ["B1", "B2"]
    assert secs[0].title == "Kayıt dondurma nasıl yapılır?"


def test_notes() -> None:
    notes = parse_notes(
        "(Değişik ikinci fıkra: 15/8/2017-KHK-694/44 md.; Aynen kabul: 1/2/2018-7078/41 md.) Metin"
    )
    assert notes[0].kind == "degisik" and notes[0].note_date == date(2017, 8, 15)
    assert parse_notes("(Mülga:RG-10/6/2020-31151)")[0].reference == "RG-10/6/2020-31151"
    assert strip_notes("(Ek:RG-1/1/2022-31700) (1) Metin") == "(1) Metin"


def test_html_units_strip_footnotes() -> None:
    html = (
        "<style>p{}</style><p class=Nor><b>Madde 2 – (Ek: 1/1/2000-1/1 md.)</b></p>"
        '<p>Metin burada.<a href="#_ftn88"><span>[88]</span></a></p><div id=ftn88><p>dipnot</p></div>'
    )
    units = units_from_html(html.encode())
    assert [u.text for u in units] == ["Madde 2 – (Ek: 1/1/2000-1/1 md.)", "Metin burada."]
    assert units[0].bold


def test_helpers() -> None:
    assert parse_tr_date("20.04.2016") == date(2016, 4, 20)
    assert parse_tr_date("Yabancı Dil Sınavları (16 Temmuz 2014)") == date(2014, 7, 16)
    assert make_short_name("Yükseköğretim Kanunu", DocType.KANUN, "2547") == "2547 sayılı Kanun"
    assert student_levels_for("Lisansüstü Eğitim ve Öğretim Yönetmeliği") == ["lisansustu"]
    assert "onlisans" in student_levels_for(
        "Önlisans ve Lisans Düzeyindeki Programlar Arasında Geçiş"
    )


def test_university_regulation_from_resmi_gazete_page() -> None:
    """Shape of the Fırat University regulation (Resmî Gazete, 8/7/2024, no. 32596)."""
    paras = [
        "FIRAT ÜNİVERSİTESİ ÖN LİSANS VE LİSANS", "EĞİTİM-ÖĞRETİM YÖNETMELİĞİ", "BİRİNCİ BÖLÜM", "Başlangıç Hükümleri",
        "Devam mecburiyeti",
        "MADDE 22- (1) Öğrenci, teorik derslerin en az %70’ine devam etmek zorundadır.",
        "(3) Sağlık raporu olan öğrencinin raporlu geçirdiği süre, devamsızlık süresinden sayılır.",
        "DÖRDÜNCÜ BÖLÜM", "Sınavlar, Değerlendirme ve Mezuniyet", "Ara sınavlar",
        "MADDE 25- (1) Her ders için en az bir ara sınav yapılır.",
        "(3) Ara sınavların başarı notuna katkısı % 40’tan az, % 60’tan fazla olamaz.",
        "Değerlendirme ve notlar",
        "MADDE 31- (1) Bir dersin başarı notu; bağıl değerlendirme sistemi ile belirlenir.",
        "(5) Bir dersin başarı notu, aşağıdaki başarı katsayısına dönüştürülür:",
        "Başarı Notu Başarı Katsayı Açıklama", "AA 4,00 Başarılı", "FF 0,00 Başarısız",
        "(6) Harf notları aşağıdaki gibi tanımlanır:", "c) Bir dersten FF notu alan öğrenci o dersi başaramamış sayılır.",
        "Yürütme", "MADDE 49- (1) Bu Yönetmelik hükümlerini Fırat Üniversitesi Rektörü yürütür.",
    ]  # fmt: skip
    html = "<html><body>" + "".join(f"<p>{x}</p>" for x in paras) + "</body></html>"
    arts, _ = parse_articles(units_from_html(html), "f")
    by = {a.number: a for a in arts}
    assert list(by) == ["22", "25", "31", "49"]
    assert by["25"].title == "Ara sınavlar" and "% 60" in by["25"].text
    assert by["22"].title == "Devam mecburiyeti" and "BÖLÜM" not in by["22"].text
    assert "AA 4,00" in by["31"].text and "FF notu" in by["31"].text
    title = "Fırat Üniversitesi Ön Lisans ve Lisans Eğitim-Öğretim Yönetmeliği"
    assert student_levels_for(title) == ["onlisans", "lisans"]


def test_scanned_decree_is_repaired() -> None:
    from mevzuatai.parse.units import Unit, tidy_ocr_units

    texts = [
        "MADDE 1- (1) Tutarlar 9o 40 artırımlı ödenir.",
        "(9) İkinci fıkra “e 25 der.",
        "(3) Üçüncü fıkra.",
        "Kabul edilecek öğrencilerin ücreti MADDE 2- (1) Ücret belirlenir.",
        "Başka bir kurumda hak kazanan öğrencilerin katkı",
        "payı tutarları",
        "MADDE 3- (1) Yeni programa tabidir.",
        "GEÇİCİ MADDE 1- (1) Geçici hüküm.",
    ]
    arts, _ = parse_articles(tidy_ocr_units([Unit(text=t) for t in texts]), "k")
    assert [a.number for a in arts] == ["1", "2", "3", "G1"]
    assert "% 40" in arts[0].text and "% 25" in arts[0].text
    assert [p.number for p in arts[0].paragraphs] == [1, 2, 3]
    assert arts[1].title == "Kabul edilecek öğrencilerin ücreti"
    assert arts[2].title == "Başka bir kurumda hak kazanan öğrencilerin katkı payı tutarları"


def test_article_header_without_a_dash() -> None:
    units = [Unit(text=t) for t in ("MADDE 9- (1) Bir.", "Son işlemler", "MADDE 10 (1) İki.", "Madde 10 (a) bendi uyarınca.")]  # fmt: skip
    arts, _ = parse_articles(units, "k")
    assert [(a.number, a.title) for a in arts] == [("9", None), ("10", "Son işlemler")]
