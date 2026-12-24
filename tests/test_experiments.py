import json
from pathlib import Path
from typing import Any

import pytest

from mevzuatai.core.config import Settings
from mevzuatai.eval.experiments import Run, load_eval_items, subsets


def test_run_writes_csv_md_and_plot(tmp_path: Path) -> None:
    s = Settings(_env_file=None, eval_dir=tmp_path)
    run = Run(s, "deneme", {"x": 1})
    run.raw({"id": "q1"})
    run.add({"varyant": "a", "alt_kume": "taslak", "recall@5": 0.5})
    run.add({"varyant": "b", "alt_kume": "taslak", "recall@5": 0.75})
    d = run.finish("Deneme", "not", "recall@5")
    assert json.loads((d / "config.json").read_text()) == {"x": 1}
    assert (d / "metrics.csv").read_text().splitlines()[0] == "varyant,alt_kume,recall@5"
    assert "| b | taslak | 0.750 |" in (d / "metrics.md").read_text()
    assert (d / "recall_at_5.png").exists() and (d / "raw.jsonl").read_text().strip()


def test_eval_items_are_split_into_subsets(tmp_path: Path) -> None:
    ds = tmp_path / "datasets"
    ds.mkdir()
    (ds / "tr_yokmevzuat_qa_draft.jsonl").write_text(
        json.dumps({"id": "q1", "soru": "s", "kaynak_maddeler": ["a"], "dogrulandi": False}) + "\n"
    )
    (ds / "smoke_20.jsonl").write_text(
        json.dumps({"id": "s1", "soru": "s", "kaynak_maddeler": ["a"]}) + "\n"
    )
    items = load_eval_items(Settings(_env_file=None, eval_dir=tmp_path))
    assert {k: len(v) for k, v in subsets(items).items()} == {"taslak": 1, "duman": 1}


def test_run_resumes_unfinished_folder_and_skips_done_work(tmp_path: Path) -> None:
    s = Settings(_env_file=None, eval_dir=tmp_path)
    run = Run(s, "deneme", {"x": 1})
    run.add({"varyant": "a", "alt_kume": "taslak", "recall@5": 0.5})
    run.cache("uretim|v|taslak|q1", {"cevap": 1.0, "sure": 2.0})
    # interrupted here: no finish(), so no metrics.md

    again = Run(s, "deneme", {"x": 1})
    assert again.dir == run.dir and again.resumed
    assert again.has_row("a", "taslak") and not again.has_row("b")
    assert again.cached("uretim|v|taslak|q1") == {"cevap": 1.0, "sure": 2.0}
    again.add({"varyant": "b", "alt_kume": "taslak", "recall@5": 0.75})
    d = again.finish("Deneme")
    md = (d / "metrics.md").read_text()
    assert "| a | taslak | 0.500 |" in md and "| b | taslak | 0.750 |" in md

    # a finished run is not resumed, and a different config never is
    assert not Run(s, "deneme", {"x": 1}).resumed
    assert not Run(s, "baska", {"x": 2}).resumed


def test_generation_resume_does_not_answer_twice(tmp_path: Path, monkeypatch: Any) -> None:
    from mevzuatai.eval import experiments as ex

    calls: list[str] = []

    def fake_metrics(svc: Any, registry: Any, it: dict[str, Any], *a: Any) -> dict[str, float]:
        calls.append(it["id"])
        if it["id"] == "q2" and len(calls) == 2:
            raise KeyboardInterrupt  # user presses Ctrl+C during the second question
        return {"cevap": 1.0, "sure": 1.0}

    monkeypatch.setattr(ex, "_answer_metrics", fake_metrics)
    monkeypatch.setattr(ex, "_ensure_index", lambda *a: None)
    monkeypatch.setattr(ex, "build_retriever", lambda *a: None)
    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a: None)
    s = Settings(_env_file=None, eval_dir=tmp_path)
    items = [
        {"id": f"q{i}", "soru": "s", "kaynak_maddeler": ["a"], "alt_kume": "taslak"}
        for i in (1, 2, 3)
    ]
    cfg = ex.RetrievalConfig()
    run = Run(s, "uretim", {"x": 1})
    with pytest.raises(KeyboardInterrupt):
        ex.generation_rows(run, s, None, "v", cfg, items, 3)  # type: ignore[arg-type]
    resumed = Run(s, "uretim", {"x": 1})
    ex.generation_rows(resumed, s, None, "v", cfg, items, 3)  # type: ignore[arg-type]
    assert calls == ["q1", "q2", "q2", "q3"]  # q1 not answered again
    assert resumed.rows[0]["n_cevaplanabilir"] == 3 and resumed.rows[0]["cevap"] == 1.0


def test_ar4_creates_candidate_pairs_file_on_first_run(tmp_path: Path, monkeypatch: Any) -> None:
    from mevzuatai.eval import experiments as ex

    class FakeLLM:
        name = "fake"

        def complete(self, *a: Any, **k: Any) -> str:
            return '{"celiski": false, "gerekce": "-"}'

    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a: FakeLLM())
    (tmp_path / "datasets").mkdir()
    s = Settings(_env_file=None, eval_dir=tmp_path)
    items = [{"id": "q1", "tip": "celiskili", "kaynak_maddeler": ["k:md1", "y:md5"]}]
    ex.ar4(s, items, ex.ArticleRegistry([]), 0)
    pairs = [
        json.loads(x)
        for x in (tmp_path / "datasets" / "ar4_conflict_pairs.jsonl").read_text().splitlines()
    ]
    assert pairs == [{"id": "q1", "ust": "k:md1", "alt": "y:md5", "etiket": None}]
