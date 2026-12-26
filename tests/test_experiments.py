import json
from pathlib import Path
from typing import Any

import pytest

from mevzuatai.core.config import Settings
from mevzuatai.eval.experiments import (
    Run,
    data_fingerprint,
    load_eval_items,
    stratified_sample,
    subsets,
)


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

    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a, **k: FakeLLM())
    (tmp_path / "datasets").mkdir()
    s = Settings(_env_file=None, eval_dir=tmp_path)
    items = [{"id": "q1", "tip": "celiskili", "kaynak_maddeler": ["k:md1", "y:md5"]}]
    ex.ar4(s, items, ex.ArticleRegistry([]), 0)
    pairs = [
        json.loads(x)
        for x in (tmp_path / "datasets" / "ar4_conflict_pairs.jsonl").read_text().splitlines()
    ]
    assert pairs == [{"id": "q1", "ust": "k:md1", "alt": "y:md5", "etiket": None}]


def test_stratified_sample_is_proportional_and_reproducible() -> None:
    counts = {"tek_madde": 250, "cok_madde": 60, "tarihe_bagli": 60, "celiskili": 36}
    items = [{"id": f"{t}-{i}", "tip": t} for t, c in counts.items() for i in range(c)]
    s = stratified_sample(items, 40)
    got = {t: sum(i["tip"] == t for i in s) for t in counts}
    assert got == {"tek_madde": 25, "cok_madde": 6, "tarihe_bagli": 6, "celiskili": 3}
    assert s == stratified_sample(items[::-1], 40)  # independent of file order
    assert len({i["id"] for i in s}) == 40
    assert stratified_sample(items[:3], 40) == items[:3] and stratified_sample(items, 0) == []


def test_fingerprint_changes_with_the_dataset() -> None:
    q = {"id": "q1", "soru": "s", "kaynak_maddeler": ["a"], "alt_kume": "taslak"}
    assert data_fingerprint([q]) == data_fingerprint([dict(q)])
    assert data_fingerprint([q]) != data_fingerprint([q | {"alt_kume": "dogrulanmis"}])
    assert data_fingerprint([q]) != data_fingerprint([q | {"soru": "başka"}])


def test_reference_date_reaches_the_answer_service(tmp_path: Path) -> None:
    from datetime import date
    from types import SimpleNamespace

    from mevzuatai.eval import experiments as ex

    seen: list[Any] = []

    class Svc:
        def answer(self, q: str, filters: Any = None) -> Any:
            seen.append(filters)
            return SimpleNamespace(not_found=True, cited=[], sentences=[], to_dict=dict)

    run = Run(Settings(_env_file=None, eval_dir=tmp_path), "x", {})
    base = {"id": "q", "soru": "s", "kaynak_maddeler": ["a"]}
    for it in (base | {"referans_tarihi": "2018-09-01"}, base):
        ex._answer_metrics(Svc(), None, it, True, run, "v", "taslak")  # type: ignore[arg-type]
    assert seen == [{"ref_date": date(2018, 9, 1)}, None]


def test_ar4_sends_full_articles_and_scores_labels(tmp_path: Path, monkeypatch: Any) -> None:
    from types import SimpleNamespace

    from mevzuatai.eval import experiments as ex

    prompts: list[str] = []
    replies = iter(["true", "true", "false", "false"])

    class FakeLLM:
        name = "fake"

        def complete(self, messages: Any, **k: Any) -> str:
            prompts.append(messages[-1].content)
            return f'{{"celiski": {next(replies)}}}'

    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a, **k: FakeLLM())
    (tmp_path / "datasets").mkdir()
    labels = [True, False, True, False]
    (tmp_path / "datasets" / "ar4_conflict_pairs.jsonl").write_text(
        "".join(
            json.dumps({"id": f"q{i}", "ust": "u", "alt": f"a{i}", "etiket": lb}) + "\n"
            for i, lb in enumerate(labels)
        )
    )
    doc = SimpleNamespace(short_name="D")
    art = SimpleNamespace(display_number="1", text="x" * 9000 + "SON")
    reg = SimpleNamespace(articles={k: (doc, art) for k in ("u", "a0", "a1", "a2", "a3")})
    d = ex.ar4(Settings(_env_file=None, eval_dir=tmp_path), [], reg, 0)  # type: ignore[arg-type]
    assert all(p.count("SON") == 2 for p in prompts)
    header, row = (d / "metrics.csv").read_text().splitlines()
    m = dict(zip(header.split(","), row.split(","), strict=True))
    assert [m[k] for k in ("tp", "fp", "fn", "tn")] == ["1", "1", "1", "1"]
    assert m["precision"] == m["recall"] == "0.5"


def test_ai_checked_set_is_its_own_subset_and_humans_take_precedence(tmp_path: Path) -> None:
    ds = tmp_path / "datasets"
    ds.mkdir()
    q = {"id": "q1", "soru": "s", "kaynak_maddeler": ["a"], "dogrulandi": False}
    (ds / "tr_yokmevzuat_qa_draft.jsonl").write_text(json.dumps(q) + "\n")
    (ds / "tr_yokmevzuat_qa_yz.jsonl").write_text(
        json.dumps(q | {"etiketleyen": "yapay_zeka"}) + "\n"
    )
    s = Settings(_env_file=None, eval_dir=tmp_path)
    assert set(subsets(load_eval_items(s))) == {"yapay_zeka"}
    (ds / "tr_yokmevzuat_qa.jsonl").write_text(json.dumps(q | {"dogrulandi": True}) + "\n")
    assert set(subsets(load_eval_items(s))) == {"dogrulanmis"}


def test_ar4_uses_ai_labels_only_without_human_labels(tmp_path: Path, monkeypatch: Any) -> None:
    from types import SimpleNamespace

    from mevzuatai.eval import experiments as ex

    fake = SimpleNamespace(name="fake", complete=lambda *a, **k: '{"celiski": true}')
    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a, **k: fake)
    ds = tmp_path / "datasets"
    (ds / "labels").mkdir(parents=True)
    pairs = ds / "ar4_conflict_pairs.jsonl"
    (ds / "labels" / "ar4_yapay_zeka.jsonl").write_text('{"id": "q0", "etiket": true}\n')
    x = (SimpleNamespace(short_name="D"), SimpleNamespace(display_number="1", text="t"))
    reg = SimpleNamespace(articles={"u": x, "a": x})
    for label, source, precision in ((None, "yapay zekâ", "1.0"), (False, "insan", "0.0")):
        pairs.write_text(json.dumps({"id": "q0", "ust": "u", "alt": "a", "etiket": label}) + "\n")
        d = ex.ar4(Settings(_env_file=None, eval_dir=tmp_path), [], reg, 0)  # type: ignore[arg-type]
        header, row = (d / "metrics.csv").read_text("utf-8").splitlines()
        m = dict(zip(header.split(","), row.split(","), strict=True))
        assert (m["etiket_kaynagi"], m["precision"]) == (source, precision)


def test_conflict_answer_is_read_with_ascii_or_turkish_key() -> None:
    from mevzuatai.eval.experiments import parse_conflict

    assert parse_conflict('{"celiski": true, "gerekce": "-"}') is True
    assert parse_conflict('{\n "çelişki": false, "gerekce": "kesik') is False
    assert parse_conflict('{"gerekce": "çelişki yok"}') is None


def test_law_numbers_and_numbers_in_words_are_not_fabrications() -> None:
    from mevzuatai.eval.experiments import has_unsupported_number

    allowed = "2547 SK 44 on beş gün içinde, otuzbeş yaşını doldurmamış"
    assert not has_unsupported_number("2547 md. 44'e göre 15 gün [K9]", allowed)
    assert not has_unsupported_number("35 yaş", allowed)
    assert has_unsupported_number("30 gün içinde", allowed)
    assert has_unsupported_number("120 AKTS", allowed)


def test_refusal_threshold_is_scored_on_held_out_questions(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import gzip
    from types import SimpleNamespace

    from mevzuatai.eval import experiments as ex

    for name in ex.DEV_RUNS:
        d = tmp_path / "results" / name
        d.mkdir(parents=True)
        with gzip.open(d / "raw.jsonl.gz", "wt", encoding="utf-8") as f:
            f.write('{"id": "dev"}\n')
    scores = {"dev": 0.9, "ok": 0.9, "lost": 0.1, "weak": 0.1, "strong": 0.8}

    def retrieve(q: str, filters: Any = None) -> Any:
        hit = SimpleNamespace(via="search", score=scores[q], article=SimpleNamespace(id="a"))
        return SimpleNamespace(articles=[hit])

    class Svc:
        def __init__(self, *a: Any) -> None: ...

        def answer(self, q: str, *a: Any, **k: Any) -> Any:
            return SimpleNamespace(not_found=False, answer="x")

    monkeypatch.setattr(ex, "build_retriever", lambda *a: SimpleNamespace(retrieve=retrieve))
    monkeypatch.setattr(ex, "_ensure_index", lambda *a: None)
    monkeypatch.setattr("mevzuatai.generation.llm.build_llm", lambda *a, **k: None)
    monkeypatch.setattr("mevzuatai.generation.answer.AnswerService", Svc)
    items = [
        {
            "id": i,
            "soru": i,
            "alt_kume": "x",
            "kaynak_maddeler": [] if i in ("weak", "strong") else ["a"],
        }
        for i in scores
    ]
    d = ex.refusal(Settings(_env_file=None, eval_dir=tmp_path), items, ex.ArticleRegistry([]), 0)
    rows = [x.split(",") for x in (d / "metrics.csv").read_text("utf-8").splitlines()[1:]]
    got = {(r[0], r[1], r[2]): (r[3], r[4]) for r in rows}
    assert got[("eşik 0.02", "ayrılmış", "cevapsız")] == ("2", "0")
    assert got[("eşik 0.2", "ayrılmış", "cevapsız")] == ("2", "1")
    assert got[("eşik 0.2", "ayrılmış", "cevaplanabilir")] == ("2", "1")
    assert got[("eşik 0.2", "geliştirme", "cevaplanabilir")] == ("1", "0")
