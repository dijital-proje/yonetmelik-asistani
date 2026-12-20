import json
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path

import pytest

from mevzuatai.core.interfaces import ChatMessage
from mevzuatai.core.models import Article, DocType, Document, Edge, EdgeType, ParsedDocument
from mevzuatai.eval.dataset_gen import DraftGenerator, eligible_articles, generate
from mevzuatai.eval.labeling import agreement, cohens_kappa, finalize, label_interactive
from mevzuatai.graph.store import InMemoryGraphStore

LONG = "Öğrenciler bu programda azami yedi yıl içinde öğrenimlerini tamamlamak zorundadır. " * 4


def test_cohens_kappa_known_values() -> None:
    # Textbook example: 50 items, po=0.7, pe=0.5 -> kappa 0.4
    a = ["e"] * 20 + ["e"] * 5 + ["h"] * 10 + ["h"] * 15
    b = ["e"] * 20 + ["h"] * 5 + ["e"] * 10 + ["h"] * 15
    assert cohens_kappa(a, b) == pytest.approx(0.4)
    assert cohens_kappa(["a", "b"], ["a", "b"]) == 1.0
    with pytest.raises(ValueError):
        cohens_kappa([], [])


def test_agreement_and_finalize(tmp_path: Path) -> None:
    draft = tmp_path / "draft.jsonl"
    items = [{"id": f"q{i}", "soru": f"s{i}", "beklenen_cevap": "c", "kaynak_maddeler": ["d:md1"],
              "tip": "tek_madde", "zorluk": "orta", "dogrulandi": False} for i in range(4)]  # fmt: skip
    draft.write_text("".join(json.dumps(x) + "\n" for x in items))
    labels = tmp_path / "labels"
    labels.mkdir()
    a = [("q0", "kabul"), ("q1", "kabul"), ("q2", "ret"), ("q3", "kabul")]
    b = [("q0", "kabul"), ("q1", "ret"), ("q2", "ret"), ("q3", "duzelt")]
    for name, rows in (("A", a), ("B", b)):
        (labels / f"{name}.jsonl").write_text(
            "".join(json.dumps({"id": i, "karar": k, "tip": "tek_madde"}) + "\n" for i, k in rows)
        )
    ag = agreement(labels, "A", "B")
    assert ag["n"] == 4 and ag["uyum_orani"] == 0.5 and len(ag["uyusmazlik"]) == 2
    (labels / "adjudication.jsonl").write_text(
        json.dumps({"id": "q3", "karar": "duzelt", "soru": "düzeltilmiş"}) + "\n"
    )
    out = tmp_path / "final.jsonl"
    stats = finalize(draft, labels, "A", "B", out)
    rows = {r["id"]: r for r in map(json.loads, out.read_text().splitlines())}
    assert stats == {"dogrulandi": 2, "ret": 1, "etiketsiz_veya_cozulmemis": 1}
    assert rows["q0"]["dogrulandi"] and rows["q3"]["soru"] == "düzeltilmiş"
    assert rows["q1"]["dogrulandi"] is False  # unresolved disagreement stays unverified
    assert "q2" not in rows


def test_label_interactive_resumable(tmp_path: Path) -> None:
    draft = tmp_path / "d.jsonl"
    draft.write_text(
        "".join(
            json.dumps(
                {
                    "id": f"q{i}",
                    "soru": "s",
                    "beklenen_cevap": "c",
                    "kaynak_maddeler": [],
                    "tip": "cevapsiz",
                }
            )
            + "\n"
            for i in range(2)
        )
    )
    out = tmp_path / "labels" / "A.jsonl"
    answers = iter(["k", "", "", "", "q"])
    n = label_interactive(
        draft, out, lambda a: "", ask=lambda _: next(answers), echo=lambda _: None
    )
    assert n == 1 and json.loads(out.read_text())["karar"] == "kabul"
    answers2 = iter(["r", "", "", ""])
    assert (
        label_interactive(
            draft, out, lambda a: "", ask=lambda _: next(answers2), echo=lambda _: None
        )
        == 1
    )


class FakeGenLLM:
    name = "fake"

    def __init__(self) -> None:
        self.n = 0

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        self.n += 1
        return json.dumps(
            {"soru": f"Soru {self.n}?", "beklenen_cevap": "Cevap.", "zorluk": "kolay"}
        )

    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> Iterator[str]:
        yield ""


def _docs() -> list[ParsedDocument]:
    law = ParsedDocument(
        document=Document(id="k", title="K", short_name="K", doc_type=DocType.KANUN, layer=1, institution="T", effective_date=date(2000, 1, 1)),
        articles=[Article(id="k:md1", document_id="k", number="1", title="Süre", text=LONG, valid_from=date(2015, 3, 1)),
                  Article(id="k:md2", document_id="k", number="2", title="Amaç", text=LONG)],
    )  # fmt: skip
    reg = ParsedDocument(
        document=Document(id="y", title="Y", short_name="Y", doc_type=DocType.YONETMELIK, layer=2, institution="YÖK"),
        articles=[Article(id="y:md5", document_id="y", number="5", title="Kayıt", text=LONG)],
    )  # fmt: skip
    return [law, reg]


def test_draft_generation_plan_and_resume(tmp_path: Path) -> None:
    docs = _docs()
    assert [a.id for _, a in eligible_articles(docs)] == ["k:md1", "y:md5"]  # "Amaç" skipped
    g = InMemoryGraphStore()
    g.add_edges(
        [
            Edge(
                source="y:md5",
                target="k:md1",
                edge_type=EdgeType.ATIF_YAPAR,
                method="regex",
                confidence=1,
                raw="",
            )
        ]
    )
    out = tmp_path / "draft.jsonl"
    plan = {"tek_madde": 2, "cok_madde": 1, "tarihe_bagli": 1, "cevapsiz": 3, "celiskili": 1}
    counts = generate(DraftGenerator(FakeGenLLM(), docs, g), out, plan, "fake")
    assert counts == plan
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert all(r["dogrulandi"] is False for r in rows)
    dated = next(r for r in rows if r["tip"] == "tarihe_bagli")
    assert dated["referans_tarihi"] == "2014-09-01" and dated["kaynak_maddeler"] == ["k:md1"]
    assert next(r for r in rows if r["tip"] == "celiskili")["kaynak_maddeler"] == ["k:md1", "y:md5"]
    # resumable: running again adds nothing
    assert generate(DraftGenerator(FakeGenLLM(), docs, g), out, plan, "fake") == plan
    assert len(out.read_text().splitlines()) == len(rows)


class LeakyLLM(FakeGenLLM):
    """Echoes prompt scaffolding into the question every other call."""

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        self.n += 1
        q = f"Kampüste varyasyon {self.n} ne zaman?" if self.n % 2 else f"Soru {self.n}?"
        return json.dumps({"soru": q})


def test_unanswerable_prompt_has_no_counter_and_leaks_are_dropped() -> None:
    gen = DraftGenerator(LeakyLLM(), _docs(), InMemoryGraphStore())
    items = list(gen.unanswerable(6))
    assert len(items) == 3
    assert all("varyasyon" not in i["soru"] for i in items)


def test_ids_continue_after_removed_items(tmp_path: Path) -> None:
    out = tmp_path / "draft.jsonl"
    plan = {"tek_madde": 0, "cok_madde": 0, "tarihe_bagli": 0, "cevapsiz": 3, "celiskili": 0}
    generate(DraftGenerator(FakeGenLLM(), _docs(), InMemoryGraphStore()), out, plan, "fake")
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["id"] for r in rows] == ["q-0001", "q-0002", "q-0003"]
    # Drop the first item (e.g. rejected during review) and fill the gap again.
    out.write_text("\n".join(json.dumps(r) for r in rows[1:]) + "\n")
    gen = DraftGenerator(FakeGenLLM(), _docs(), InMemoryGraphStore())
    gen.llm.n = 100  # type: ignore[attr-defined]  # new, distinct questions
    generate(gen, out, plan, "fake")
    ids = [json.loads(x)["id"] for x in out.read_text().splitlines()]
    assert len(ids) == len(set(ids)) == 3
    assert ids[-1] == "q-0004"


def test_resume_does_not_reuse_sources(tmp_path: Path) -> None:
    """Questions are deduplicated by source, not only by wording (fresh LLM text each run)."""
    docs = _docs()
    g = InMemoryGraphStore()
    out = tmp_path / "draft.jsonl"
    plan = {"tek_madde": 1, "cok_madde": 0, "tarihe_bagli": 0, "cevapsiz": 0, "celiskili": 0}
    generate(DraftGenerator(FakeGenLLM(), docs, g), out, plan, "fake")
    gen = DraftGenerator(FakeGenLLM(), docs, g)
    gen.llm.n = 100  # type: ignore[attr-defined]  # different wording on the second run
    plan["tek_madde"] = 5  # more than the two eligible articles
    counts = generate(gen, out, plan, "fake")
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    sources = [tuple(r["kaynak_maddeler"]) for r in rows]
    assert counts["tek_madde"] == 2 and len(sources) == len(set(sources)) == 2
