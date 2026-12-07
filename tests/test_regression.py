import json
from pathlib import Path
from typing import Any

from mevzuatai.eval.answer_eval import summarize_answers
from mevzuatai.eval.regression import (
    compare,
    diff_docs,
    fingerprint,
    manifest_docs,
    run_regression,
)


def _manifest(path: Path, docs: dict[str, str], failed: tuple[str, ...] = ()) -> None:
    lines = [json.dumps({"id": k, "status": "ok", "sha256": v}) for k, v in docs.items()]
    lines += [json.dumps({"id": k, "status": "failed", "sha256": None}) for k in failed]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_manifest_docs_skips_failed(tmp_path: Path) -> None:
    m = tmp_path / "manifest.jsonl"
    _manifest(m, {"a": "1", "b": "2"}, failed=("c",))
    assert manifest_docs(m) == {"a": "1", "b": "2"}
    assert manifest_docs(tmp_path / "missing.jsonl") == {}


def test_fingerprint_is_order_independent() -> None:
    assert fingerprint({"a": "1", "b": "2"}) == fingerprint({"b": "2", "a": "1"})
    assert fingerprint({"a": "1"}) != fingerprint({"a": "2"})


def test_diff_docs() -> None:
    ch = diff_docs({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "X", "d": "4"})
    assert (ch.added, ch.removed, ch.modified) == (["d"], ["c"], ["b"])
    assert ch.any
    assert not diff_docs({"a": "1"}, {"a": "1"}).any


def test_compare_flags_only_drops_beyond_tolerance() -> None:
    old = {"duman_getirme": {"hit@5": 1.0, "mrr": 0.85}}
    new = {"duman_getirme": {"hit@5": 0.95, "mrr": 0.84}, "duman_cevap": {"kaynakli_oran": 1.0}}
    rows = {r["metrik"]: r for r in compare(old, new, tolerance=0.02)}
    assert rows["duman_getirme.hit@5"]["gerileme"] is True
    assert rows["duman_getirme.mrr"]["gerileme"] is False
    assert rows["duman_cevap.kaynakli_oran"]["onceki"] is None
    assert rows["duman_cevap.kaynakli_oran"]["gerileme"] is False


def test_summarize_answers() -> None:
    rows = [
        {"tur": "cevaplanabilir", "basarili": True, "gold_cited": True},
        {"tur": "cevaplanabilir", "basarili": True, "gold_cited": False},
        {"tur": "cevapsiz", "basarili": True, "gold_cited": False},
    ]
    sm = summarize_answers(rows)
    assert sm["kaynakli_oran"] == 1.0
    assert sm["altin_atif_oran"] == 0.5
    assert sm["bulunamadi_oran"] == 1.0


def test_run_regression_lifecycle(tmp_path: Path) -> None:
    m, state, results = tmp_path / "manifest.jsonl", tmp_path / "state.json", tmp_path / "res"
    _manifest(m, {"a": "1"})
    scores = iter([0.9, 0.9, 0.7])
    rebuilt: list[int] = []

    def evaluate() -> dict[str, Any]:
        return {"duman_getirme": {"hit@5": next(scores)}}

    # First run: no baseline yet, always evaluates.
    r1 = run_regression(m, state, results, evaluate, rebuild=lambda: rebuilt.append(1))
    assert r1.ran and not r1.regressed and r1.out_dir is not None
    assert rebuilt == []  # baseline run never rebuilds
    assert (r1.out_dir / "report.md").exists()

    # Unchanged manifest: skipped.
    r2 = run_regression(m, state, results, evaluate)
    assert not r2.ran

    # Forced without changes: evaluates but does not rebuild.
    r3 = run_regression(m, state, results, evaluate, rebuild=lambda: rebuilt.append(3), force=True)
    assert r3.ran and not r3.regressed
    assert 3 not in rebuilt

    # Document changed: rebuild + evaluate, drop 0.9 -> 0.7 is a regression.
    _manifest(m, {"a": "2"})
    r4 = run_regression(m, state, results, evaluate, rebuild=lambda: rebuilt.append(4))
    assert r4.ran and r4.regressed and r4.changes.modified == ["a"]
    assert 4 in rebuilt
    assert json.loads(state.read_text())["docs"] == {"a": "2"}
