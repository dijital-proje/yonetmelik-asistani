"""Article-level diff between two downloaded versions of a document."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from mevzuatai.feedback import versions


def _fake_svc(doc_versions: list[int]) -> Any:
    doc = SimpleNamespace(
        document=SimpleNamespace(versions=[SimpleNamespace(version=v) for v in doc_versions])
    )
    return SimpleNamespace(registry=SimpleNamespace(documents={"d1": doc}))


def test_diff_reports_added_removed_and_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    texts = {
        1: {"1": "Amaç aynı.", "2": "Süre dört yıldır.", "3": "Eski hüküm."},
        2: {"1": "Amaç aynı.", "2": "Süre beş yıldır.", "4": "Yeni hüküm."},
    }
    monkeypatch.setattr(versions, "_articles_for_version", lambda _svc, _doc, v: texts[v])
    out = versions.diff_versions(_fake_svc([1, 2]), "d1", 1, 2)
    by_num = {c["number"]: c for c in out["changes"]}
    assert (out["document_id"], out["from"], out["to"]) == ("d1", 1, 2)
    assert set(by_num) == {"2", "3", "4"}  # unchanged article 1 is omitted
    assert by_num["2"]["status"] == "değişti"
    assert "-Süre dört yıldır." in by_num["2"]["diff"]
    assert "+Süre beş yıldır." in by_num["2"]["diff"]
    assert by_num["3"]["status"] == "kaldırıldı"
    assert by_num["4"]["status"] == "eklendi"


def test_unknown_document_or_version_is_404() -> None:
    svc = _fake_svc([1])
    with pytest.raises(HTTPException) as e:
        versions.diff_versions(svc, "yok", 1, 2)
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e:
        versions.diff_versions(svc, "d1", 3, 1)
    assert e.value.status_code == 404
