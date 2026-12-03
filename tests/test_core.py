from datetime import date

from fastapi.testclient import TestClient

from mevzuatai.api.main import app
from mevzuatai.core.config import Settings, load_yaml
from mevzuatai.core.models import LAYER_BY_TYPE, Article, DocType


def test_settings_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.manifest_path.name == "manifest.jsonl"
    assert s.llm_provider == "ollama"


def test_yaml_configs_load() -> None:
    app_cfg = load_yaml("app.yaml")
    assert "disclaimer" in app_cfg
    models = load_yaml("models.yaml")
    assert models["embedding"]["default"] == "BAAI/bge-m3"


def test_layer_mapping_covers_all_types() -> None:
    assert set(LAYER_BY_TYPE) == set(DocType)
    assert LAYER_BY_TYPE[DocType.KANUN] == 1
    assert LAYER_BY_TYPE[DocType.SSS] == 4


def test_article_display_number() -> None:
    a = Article(id="d:mdG1", document_id="d", number="G1", text="x", valid_from=date(2020, 1, 1))
    assert a.display_number == "Geçici 1"


def test_health_endpoint() -> None:
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
