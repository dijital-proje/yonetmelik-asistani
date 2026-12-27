import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mevzuatai.api.auth import hash_password
from mevzuatai.api.main import app
from mevzuatai.api.services import get_services
from mevzuatai.core.config import Settings
from mevzuatai.core.models import Article, DocType, Document, Paragraph, ParsedDocument
from mevzuatai.db import session_factory
from mevzuatai.generation.answer import Answer
from mevzuatai.retrieval.retriever import ArticleRegistry


class FakeAnswerService:
    def answer(
        self, q: str, filters: dict[str, Any] | None = None, profile: dict[str, Any] | None = None
    ) -> Answer:
        nf = "yemek" in q.lower()
        return Answer(
            question=q, answer="Bulunamadı" if nf else "Süre yedi yıldır [2547 sayılı Kanun, md. 44].",
            raw_answer="", sources=[{"article_id": "k:md44"}], cited=[] if nf else ["k:md44"],
            confidence=0.0 if nf else 0.9, not_found=nf, llm="fake",
        )  # fmt: skip


class FakeServices:
    def __init__(self, tmp: Path) -> None:
        self.settings = Settings(
            _env_file=None, data_dir=tmp / "data", eval_dir=tmp / "eval",
            database_url=f"sqlite:///{tmp / 'api.db'}", admin_username="admin",
            admin_password_hash=hash_password("gizli-parola"), session_secret="test",
        )  # fmt: skip
        doc = ParsedDocument(
            document=Document(id="k", title="Yükseköğretim Kanunu", short_name="2547 sayılı Kanun",
                              doc_type=DocType.KANUN, layer=1, institution="TBMM"),
            articles=[Article(id="k:md44", document_id="k", number="44", title="Süreler", text="Azami süre yedi yıl.",
                              paragraphs=[Paragraph(number=1, text="Azami süre yedi yıl.")])],
        )  # fmt: skip
        self.registry = ArticleRegistry([doc])
        self.db = session_factory(self.settings.database_url)
        self.answer_service = FakeAnswerService()
        self.app_cfg = {"disclaimer": "uyarı"}

    def refresh_publication(self) -> None:
        from mevzuatai.db import DocumentState

        with self.db() as s:
            self.registry.unpublished = {
                r.document_id for r in s.query(DocumentState).filter_by(published=False)
            }


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    svc = FakeServices(tmp_path)
    app.dependency_overrides[get_services] = lambda: svc
    c = TestClient(app)
    c.svc = svc  # type: ignore[attr-defined]
    yield c  # type: ignore[misc]
    app.dependency_overrides.clear()


def test_ask_logs_masked_question_and_feedback(client: TestClient) -> None:
    r = client.post(
        "/api/ask",
        json={"question": "Öğrenci numaram 2021123456, azami süre ne?", "entry_year": 2020},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["cited"] == ["k:md44"] and body["query_id"]
    from mevzuatai.db import QueryLog

    with client.svc.db() as s:  # type: ignore[attr-defined]
        q = s.get(QueryLog, body["query_id"])
        assert (
            q is not None
            and "2021123456" not in q.question
            and q.topic == "2547 sayılı Kanun, md. 44 – Süreler"
        )
    fb = client.post(
        "/api/feedback", json={"query_id": body["query_id"], "rating": -1, "wrong_source": True}
    )
    assert fb.status_code == 200
    assert client.post("/api/feedback", json={"query_id": 999, "rating": 1}).status_code == 404


def test_admin_requires_login(client: TestClient) -> None:
    assert client.get("/api/admin/dashboard").status_code == 401
    assert (
        client.post(
            "/api/admin/login", json={"username": "admin", "password": "yanlis"}
        ).status_code
        == 401
    )


def test_dashboard_from_real_logs_and_correction_flow(client: TestClient) -> None:
    q1 = client.post("/api/ask", json={"question": "Azami süre ne kadar?"}).json()["query_id"]
    client.post("/api/ask", json={"question": "Yemekhane ücreti ne kadar?"})
    client.post("/api/feedback", json={"query_id": q1, "rating": -1, "comment": "yanlış"})
    assert (
        client.post(
            "/api/admin/login", json={"username": "admin", "password": "gizli-parola"}
        ).status_code
        == 200
    )

    d = client.get("/api/admin/dashboard").json()
    assert d["totals"]["questions"] == 2 and d["totals"]["not_found"] == 1
    assert d["unanswered"][0]["question"].startswith("Yemekhane")
    assert d["low_rated"][0]["query_id"] == q1
    assert d["confusing_articles"][0]["article_id"] == "k:md44"
    assert d["top_topics"][0]["topic"] == "2547 sayılı Kanun, md. 44 – Süreler"

    fid = client.get("/api/admin/feedback").json()[0]["id"]
    bad = client.post(
        f"/api/admin/feedback/{fid}",
        json={"corrected_answer": "x", "corrected_sources": ["yok:md1"]},
    )
    assert bad.status_code == 400
    ok = client.post(
        f"/api/admin/feedback/{fid}",
        json={"corrected_answer": "Yedi yıl.", "corrected_sources": ["k:md44"]},
    )
    assert ok.status_code == 200
    cand = [json.loads(x) for x in Path(ok.json()["candidate_file"]).read_text().splitlines()]
    assert cand[-1]["dogrulandi"] is False and cand[-1]["kaynak_maddeler"] == ["k:md44"]


def test_publish_toggle_hides_document(client: TestClient) -> None:
    client.post("/api/admin/login", json={"username": "admin", "password": "gizli-parola"})
    assert (
        client.post("/api/admin/documents/k/publish", json={"published": False}).status_code == 200
    )
    assert client.get("/api/documents").json()[0]["published"] is False
    assert client.svc.registry.get("k:md44") is None  # type: ignore[attr-defined]


def test_topic_label_is_cut_at_a_word_boundary() -> None:
    from types import SimpleNamespace

    from mevzuatai.analytics.logging import _topic

    doc = SimpleNamespace(short_name="2547 SK", title="Yükseköğretim Kanunu")
    art = SimpleNamespace(display_number="44", title="Diploma alma, " * 12)
    svc = SimpleNamespace(registry=SimpleNamespace(articles={"k:md44": (doc, art)}))
    label = _topic(["k:md44"], svc)  # type: ignore[arg-type]
    assert label is not None and len(label) <= 100 and label.endswith("…")
    assert label.startswith("2547 SK, md. 44 – Diploma alma,") and not label[:-1].endswith(" ")


def test_university_choice_reaches_the_search_and_the_form(client: TestClient) -> None:
    from mevzuatai.api.main import AskRequest, _filters

    svc = client.svc  # type: ignore[attr-defined]
    assert client.get("/api/config").json()["universities"] == []
    doc = ParsedDocument(
        document=Document(id="f", title="F", short_name="F", doc_type=DocType.YONETMELIK, layer=3,
                          institution="Fırat Üniversitesi"),
        articles=[],
    )  # fmt: skip
    svc.registry.documents["f"] = doc
    assert client.get("/api/config").json()["universities"] == ["Fırat Üniversitesi"]
    svc.registry.unpublished = {"f"}
    assert client.get("/api/config").json()["universities"] == []
    filters, profile = _filters(AskRequest(question="vize?", university="Fırat Üniversitesi"))
    assert filters == {"university": "Fırat Üniversitesi"}
    assert profile == {"entry_year": None, "level": None}
