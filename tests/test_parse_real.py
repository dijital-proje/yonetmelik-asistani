"""M2 acceptance: article counts of real documents vs. counts verified against the originals.

Verification method (2026-12-03, see docs/parse_verification.md): article headers were
counted independently in the original PDF text (line-start "MADDE n –" regex over PyMuPDF
output, a different code path from the HTML-based parser), the parsed numbering sequence was
read in full, and every disagreement was resolved by reading the source text. Skipped when
`make parse` has not been run (e.g. in CI).
"""

import json
from pathlib import Path

import pytest

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"

# doc_id -> (expected article count, expected numbering sequence or None)
VERIFIED = {
    # Lisansüstü Eğitim ve Öğretim Yönetmeliği: md. 1-38 + geçici 1-2
    "mvz-7-5-21510": (40, [*map(str, range(1, 37)), "G1", "G2", "37", "38"]),
    # Önlisans/Lisans Geçiş, Çift Anadal, Yan Dal ... Yönetmeliği: md. 1-28 + ek 1-3 + geçici 1-2
    "mvz-7-5-13948": (33, [*map(str, range(1, 27)), "E1", "E2", "E3", "G1", "G2", "27", "28"]),
    # Açık Yükseköğretim Yönetmeliği: md. 1-17 + one unnumbered "Geçici Madde –"
    "mvz-7-5-10172": (18, [*map(str, range(1, 16)), "G0.1", "16", "17"]),
    # Yurtdışı Yükseköğretim Diplomaları Tanıma ve Denklik Yönetmeliği
    "mvz-7-5-24138": (22, [*map(str, range(1, 16)), "E1", "G1", "G2", "G3", "G4", "16", "17"]),
    # Lisans Öğrenimlerini Tamamlamayan ... Önlisans Diploması Yönetmeliği
    "mvz-7-5-8308": (7, [*map(str, range(1, 8))]),
    # YÖK Uzaktan Öğretime İlişkin Usul ve Esaslar
    "egitim-yuksekogretim-kurumlarinda-uzaktan-ogretime-iliski": (
        21,
        [*map(str, range(1, 19)), "G1", "19", "20"],
    ),
    # 3843 sayılı Kanun (ikili öğretim)
    "mvz-1-5-3843": (22, [*map(str, range(1, 19)), "G1", "G2", "19", "20"]),
    # 2914 sayılı Kanun: md. 1-23, ek 1-4, geçici 1-10 + 2 provisions of amending laws
    "mvz-1-5-2914": (
        39,
        [
            *map(str, range(1, 22)),
            "E1",
            "E2",
            "E3",
            "E4",
            *[f"G{i}" for i in range(1, 11)],
            "22",
            "23",
            "X4048-G2",
            "X4505-5",
        ],
    ),
}


def _load(doc_id: str) -> dict:
    p = PROCESSED / f"{doc_id}.json"
    if not p.exists():
        pytest.skip(f"{p.name} yok; önce `make parse` çalıştırın")
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.mark.parametrize("doc_id", sorted(VERIFIED))
def test_article_counts_match_originals(doc_id: str) -> None:
    count, seq = VERIFIED[doc_id]
    nums = [a["number"] for a in _load(doc_id)["articles"]]
    assert len(nums) == count
    if seq is not None:
        assert nums == seq


def test_2547_main_body() -> None:
    nums = [a["number"] for a in _load("mvz-1-5-2547")["articles"]]
    main = {n for n in nums if n.isdigit()}
    assert main == {str(i) for i in range(1, 69)}
    assert {f"53/{s}" for s in "ABCÇDEFG"} <= set(nums)
    assert {f"E{i}" for i in range(1, 49)} <= set(nums)
    # Geçici 47 has no heading in the official consolidated text (only listed in the
    # amendment table), so it is legitimately absent; 30 and 34 appear twice in the source.
    gecici = [n for n in nums if n.startswith("G")]
    assert set(gecici) == {f"G{i}" for i in range(1, 87)} - {"G47"}
    assert gecici.count("G30") == 2 and gecici.count("G34") == 2


def test_2547_article_54_discipline_clauses() -> None:
    a = next(x for x in _load("mvz-1-5-2547")["articles"] if x["number"] == "54")
    assert a["title"] == "Öğrencilerin disiplin işleri"
    p1 = a["paragraphs"][0]
    assert [c["label"] for c in p1["clauses"]] == ["a", "b", "c", "ç", "d"]
