import json
from pathlib import Path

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
