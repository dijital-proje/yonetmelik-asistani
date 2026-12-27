"""Command-line entry point: `uv run mevzuatai <command>`."""

from __future__ import annotations

import typer

app = typer.Typer(no_args_is_help=True, help="MevzuatAI komut satırı aracı")


@app.command()
def info() -> None:
    """Show effective configuration."""
    from mevzuatai.core.config import get_settings

    s = get_settings()
    for key in ("data_dir", "database_url", "qdrant_url", "llm_provider", "llm_model"):
        typer.echo(f"{key}: {getattr(s, key)}")


def _setup_logging(verbose: bool) -> None:
    import logging

    from rich.logging import RichHandler

    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(show_path=False)],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command()
def ingest(
    limit: int = typer.Option(0, help="Yalnızca ilk N belge (0 = hepsi)"),
    local: bool = typer.Option(False, "--local", help="Yalnızca üniversite/fakülte belgeleri"),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """M1: kaynakları keşfet, indir, manifest'i güncelle."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.ingest.pipeline import run_ingest

    _setup_logging(verbose)
    report = run_ingest(get_settings(), limit=limit or None, local_only=local)
    typer.echo(f"Seçilen: {report['selected']}  Manifest: {report['manifest_summary']}")
    typer.echo(f"Elenen (öğrenci dışı/yinelenen): {len(report['rejected'])}")
    for f in report["failed"]:
        typer.echo(f"  BAŞARISIZ {f['title']}: {f['reason']}")


@app.command()
def parse(
    only: str = typer.Option("", help="Yalnızca bu belge kimliği"),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """M2: indirilen belgeleri maddelere ayrıştır."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.parse.pipeline import run_parse

    _setup_logging(verbose)
    stats = run_parse(get_settings(), only=only or None)
    ok = [s for s in stats if not s.error]
    typer.echo(f"Ayrıştırılan: {len(ok)}/{len(stats)}  Toplam madde: {sum(s.articles for s in ok)}")


@app.command()
def graph(
    no_db: bool = typer.Option(False, "--no-db", help="PostgreSQL'e yazma"),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """M3: atıf grafını çıkar."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.graph.pipeline import run_graph

    _setup_logging(verbose)
    stats = run_graph(get_settings(), use_postgres=not no_db)
    for k, v in stats.items():
        typer.echo(f"{k}: {v}")


@app.command()
def index(
    strategy: str = typer.Option("article", help="fixed | paragraph | article"),
    embedder: str = typer.Option("", help="Embedding modeli (boş = ayarlardaki)"),
    all_variants: bool = typer.Option(
        False, "--all", help="Deneyler için tüm bölütleme ve embedding türevleri"
    ),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """M4: bölütle ve Qdrant'a indeksle."""
    from mevzuatai.core.config import get_settings, load_yaml
    from mevzuatai.index.pipeline import build_index
    from mevzuatai.parse.pipeline import load_parsed

    _setup_logging(verbose)
    s = get_settings()
    docs = load_parsed(s)
    variants = [(strategy, embedder or s.embedding_model)]
    if all_variants:
        emb = [m["name"] for m in load_yaml("models.yaml", s.config_dir)["embedding"]["options"]]
        variants = [(st, s.embedding_model) for st in ("article", "paragraph", "fixed")]
        variants += [("article", e) for e in emb if e != s.embedding_model]
    for st, em in variants:
        meta = build_index(s, st, em, docs=docs)
        typer.echo(f"{meta['collection']}: {meta['chunks']} parça, {meta['seconds']} sn")


@app.command()
def search(
    query: str,
    k: int = typer.Option(8),
    ref_date: str = typer.Option("", help="YYYY-AA-GG referans tarihi"),
    no_rerank: bool = typer.Option(False),
) -> None:
    """Getirme hattını tek bir sorgu için çalıştır (hata ayıklama)."""
    from datetime import date

    from mevzuatai.core.config import get_settings
    from mevzuatai.retrieval.factory import build_retriever, default_config

    s = get_settings()
    cfg = default_config(s)
    cfg.final_k = k
    cfg.rerank = not no_rerank
    r = build_retriever(s, cfg)
    filters = {"ref_date": date.fromisoformat(ref_date)} if ref_date else None
    res = r.retrieve(query, filters)
    typer.echo(f"Genişletilmiş sorgu: {res.expanded_query}")
    for i, a in enumerate(res.articles, 1):
        typer.echo(
            f"{i:2}. [{a.score:7.3f}] {a.via[:4]} K{a.document.layer} {a.citation_label}"
            f" – {(a.article.title or '')[:60]} {' '.join(a.warnings)}"
        )


@app.command("smoke-retrieval")
def smoke_retrieval(
    dataset: str = typer.Option("eval/datasets/smoke_20.jsonl"),
    k: int = typer.Option(5, help="Kabul eşiği: doğru madde ilk k içinde"),
) -> None:
    """M4 duman testi: doğru madde ilk k sonuç içinde mi?"""
    import json
    from datetime import datetime
    from pathlib import Path

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.retrieval_eval import evaluate_retrieval, load_jsonl
    from mevzuatai.retrieval.factory import build_retriever

    s = get_settings()
    res = evaluate_retrieval(build_retriever(s), load_jsonl(Path(dataset)))
    for r in res["rows"]:
        mark = "✔" if r[f"hit@{k}"] else "✘"
        typer.echo(f"{mark} {r['id']} ilk_isabet={r['ilk_isabet']}  {r['soru'][:70]}")
    sm = res["summary"]
    typer.echo(
        f"hit@{k}={sm[f'hit@{k}']:.2f} hit@1={sm['hit@1']:.2f} MRR={sm['mrr']:.3f} ort.süre={sm['ms_mean']:.0f}ms"
    )
    out = s.eval_dir / "results" / f"{datetime.now():%Y-%m-%d}_smoke_retrieval"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8"
    )


@app.command("smoke-answer")
def smoke_answer(
    answerable: str = typer.Option("eval/datasets/smoke_20.jsonl"),
    unanswerable: str = typer.Option("eval/datasets/smoke_unanswerable_5.jsonl"),
    no_verify: bool = typer.Option(False),
    name: str = typer.Option("smoke_answer", help="Sonuç klasörünün adı"),
    no_national_rules: bool = typer.Option(
        False, help="Kanun ve YÖK sorularında cevabı modele yazdır"
    ),
) -> None:
    """M5 duman testi: cevaplar kaynaklı mı, cevapsız sorularda 'bulunamadı' deniyor mu?"""
    import json
    from datetime import datetime
    from pathlib import Path
    from typing import Any

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.answer_eval import evaluate_answers
    from mevzuatai.eval.retrieval_eval import load_jsonl
    from mevzuatai.generation.answer import AnswerService, GenerationConfig
    from mevzuatai.generation.llm import build_llm
    from mevzuatai.retrieval.factory import build_retriever, default_config

    _setup_logging(False)
    s = get_settings()
    cfg = default_config(s)
    cfg.national_rules = cfg.national_rules and not no_national_rules
    svc = AnswerService(
        build_retriever(s, cfg), build_llm(s), GenerationConfig(verify=not no_verify)
    )

    def show(r: dict[str, Any]) -> None:
        typer.echo(
            f"{'✔' if r['basarili'] else '✘'} {r['id']} güven={r['confidence']:.2f} | {r['answer'][:150]}"
        )

    res = evaluate_answers(
        svc, load_jsonl(Path(answerable)), load_jsonl(Path(unanswerable)), on_row=show
    )
    rows, sm = res["rows"], res["summary"]
    typer.echo(
        f"Kaynaklı cevap: {sm['kaynakli_oran']:.0%} | altın maddeye atıf: {sm['altin_atif_oran']:.0%}"
        f" | 'bulunamadı': {sm['bulunamadi_oran']:.0%} (n={int(sm['n_cevaplanabilir'])}+{int(sm['n_cevapsiz'])})"
    )
    if "icerik_oran" in sm:
        typer.echo(
            f"Beklenen bilgi cevapta: {sm['icerik_oran']:.0%}"
            f" | başka üniversiteden kaynak: {int(sm['yabanci_kaynak'])}"
        )
    out = (
        s.eval_dir
        / "results"
        / f"{datetime.now():%Y-%m-%d}_{name}{'_noverify' if no_verify else ''}"
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )


@app.command("hash-password")
def hash_password_cmd(password: str = typer.Option(..., prompt=True, hide_input=True)) -> None:
    """Yönetici parolası için bcrypt hash'i üret (.env MEVZUATAI_ADMIN_PASSWORD_HASH)."""
    from mevzuatai.api.auth import hash_password

    typer.echo(hash_password(password))


@app.command("create-admin")
def create_admin(
    username: str = typer.Option(...),
    password: str = typer.Option(..., prompt=True, hide_input=True, confirmation_prompt=True),
) -> None:
    """Veritabanında yönetici kullanıcısı oluştur/güncelle."""
    from mevzuatai.api.auth import hash_password
    from mevzuatai.core.config import get_settings
    from mevzuatai.db import AdminUser, session_factory

    with session_factory(get_settings().database_url)() as s, s.begin():
        u = s.query(AdminUser).filter_by(username=username).first() or AdminUser(username=username)
        u.password_hash = hash_password(password)
        s.add(u)
    typer.echo(f"Yönetici hazır: {username}")


DRAFT = "eval/datasets/tr_yokmevzuat_qa_draft.jsonl"
LABELS = "eval/datasets/labels"
AR4_PAIRS = "eval/datasets/ar4_conflict_pairs.jsonl"


@app.command("dataset-generate")
def dataset_generate(
    tek: int = typer.Option(250), cok: int = typer.Option(60), tarih: int = typer.Option(60),
    cevapsiz: int = typer.Option(60), celiskili: int = typer.Option(70), out: str = typer.Option(DRAFT),
) -> None:  # fmt: skip
    """M9: maddelerden TASLAK soru-cevap üret (dogrulandi=false). Kaldığı yerden devam eder."""
    from pathlib import Path

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.dataset_gen import DraftGenerator, generate
    from mevzuatai.generation.llm import build_llm
    from mevzuatai.graph.pipeline import load_graph
    from mevzuatai.parse.pipeline import load_parsed

    _setup_logging(False)
    s = get_settings()
    llm = build_llm(s)
    plan = {
        "tek_madde": tek,
        "cok_madde": cok,
        "tarihe_bagli": tarih,
        "cevapsiz": cevapsiz,
        "celiskili": celiskili,
    }
    counts = generate(DraftGenerator(llm, load_parsed(s), load_graph(s)), Path(out), plan, llm.name)
    typer.echo(f"Taslak sayıları: {counts} (toplam {sum(counts.values())})")


@app.command("label")
def label(annotator: str, draft: str = typer.Option(DRAFT), limit: int = typer.Option(0)) -> None:
    """M9: terminalde taslak soruları etiketle (kaldığı yerden devam eder)."""
    from pathlib import Path

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.labeling import label_interactive
    from mevzuatai.parse.pipeline import load_parsed

    arts = {
        a.id: f"{d.document.short_name}, md. {a.display_number}\n{a.text}"
        for d in load_parsed(get_settings())
        for a in d.articles
    }
    n = label_interactive(
        Path(draft),
        Path(LABELS) / f"{annotator}.jsonl",
        lambda aid: arts.get(aid, "(madde yok)"),
        limit=limit or None,
    )
    typer.echo(f"{n} soru etiketlendi.")


@app.command("label-agree")
def label_agree(a: str, b: str) -> None:
    """M9: iki etiketleyici arasında uyum (Cohen's kappa) ve uyuşmazlık listesi."""
    import json
    from pathlib import Path

    from mevzuatai.eval.labeling import agreement

    typer.echo(json.dumps(agreement(Path(LABELS), a, b), ensure_ascii=False, indent=1))


@app.command("label-finalize")
def label_finalize(
    a: str,
    b: str,
    draft: str = typer.Option(DRAFT),
    out: str = typer.Option("eval/datasets/tr_yokmevzuat_qa.jsonl"),
) -> None:
    """M9: uzlaşılan/hakemle çözülen soruları dogrulandi=true olarak final sete yaz."""
    from pathlib import Path

    from mevzuatai.eval.labeling import finalize

    typer.echo(finalize(Path(draft), Path(LABELS), a, b, Path(out)))


@app.command("label-finalize-ai")
def label_finalize_ai(
    draft: str = typer.Option(DRAFT),
    labels: str = typer.Option(f"{LABELS}/yapay_zeka.jsonl"),
    out: str = typer.Option("eval/datasets/tr_yokmevzuat_qa_yz.jsonl"),
) -> None:
    """M9: yapay zekâ etiketleriyle ayrı bir set yaz (dogrulandi=false kalır)."""
    from pathlib import Path

    from mevzuatai.eval.labeling import finalize_ai

    typer.echo(finalize_ai(Path(draft), Path(labels), Path(out)))


@app.command("label-page")
def label_page(
    draft: str = typer.Option(DRAFT),
    pairs: str = typer.Option(AR4_PAIRS),
    out: str = typer.Option("eval/etiketleme.html"),
) -> None:
    """M9/M10: tarayıcıda açılan, kurulum gerektirmeyen etiketleme sayfasını üret."""
    from pathlib import Path

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.label_page import build_page
    from mevzuatai.parse.pipeline import load_parsed

    stats = build_page(Path(draft), Path(pairs), load_parsed(get_settings()), Path(out))
    typer.echo(f"{out}: {stats}")


@app.command("ar4-finalize")
def ar4_finalize_cmd(a: str, b: str, pairs: str = typer.Option(AR4_PAIRS)) -> None:
    """M10: iki etiketleyicinin AR-4 kararlarını birleştir (kappa + çözülmemiş çiftler)."""
    import json
    from pathlib import Path

    from mevzuatai.eval.labeling import ar4_finalize

    typer.echo(
        json.dumps(ar4_finalize(Path(pairs), Path(LABELS), a, b), ensure_ascii=False, indent=1)
    )


@app.command("eval")
def eval_cmd(
    exp: str = typer.Argument(
        "ablation", help="ar1 | ar2 | ar3 | ar4 | ar5 | ablation | ret | all"
    ),
    n_gen: int = typer.Option(
        40, help="Üretim deneylerinde alt küme başına soru sayısı (0 = üretimsiz)"
    ),
    max_items: int = typer.Option(0, help="Hızlı deneme için soru sınırı"),
) -> None:
    """M10: Ar-Ge deneylerini çalıştır; sonuçlar eval/results/<tarih>_<ad>/ altına yazılır."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.experiments import run_experiment

    _setup_logging(False)
    for d in run_experiment(get_settings(), exp, n_gen=n_gen, max_items=max_items or None):
        typer.echo(f"Sonuç: {d}")


@app.command("eval-cevaplanabilirlik")
def eval_answerability(
    bolum: str = typer.Option("test", help="gelistirme (istem geliştirme) | test (bir kez, ayrılmış)"),
) -> None:
    """M12 / AR-6: cevaplanabilirlik denetimini ölç (sonuç eval/results/<tarih>_ar6_.../)."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.answerability_eval import run_ar6

    _setup_logging(False)
    typer.echo(f"Sonuç: {run_ar6(get_settings(), bolum)}")


@app.command("eval-kalibrasyon")
def eval_calibration() -> None:
    """M12 / AR-7: güven skorunun kalibrasyonu (AR-5 cevaplarında öğren, AR-6 testinde sına)."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.calibration_eval import ar7

    _setup_logging(False)
    typer.echo(f"Sonuç: {ar7(get_settings())}")


@app.command("eval-regression")
def eval_regression(
    force: bool = typer.Option(False, "--force", help="Manifest değişmese de çalıştır"),
    rebuild: bool = typer.Option(True, help="Değişiklik varsa önce parse + graph + index çalıştır"),
    no_answer: bool = typer.Option(False, "--no-answer", help="Cevap duman testini atla (LLM yok)"),
    max_items: int = typer.Option(0, help="Veri seti getirme değerlendirmesinde soru sınırı"),
    tolerance: float = typer.Option(0.02, help="Gerileme sayılacak en küçük düşüş"),
) -> None:
    """M8: belge/sürüm değişince değerlendirmeyi yeniden çalıştır ve önceki sonuçla kıyasla."""
    from pathlib import Path
    from typing import Any

    from mevzuatai.core.config import get_settings
    from mevzuatai.eval.answer_eval import evaluate_answers
    from mevzuatai.eval.experiments import load_eval_items
    from mevzuatai.eval.regression import run_regression
    from mevzuatai.eval.retrieval_eval import evaluate_retrieval, load_jsonl
    from mevzuatai.retrieval.factory import build_retriever

    _setup_logging(False)
    s = get_settings()
    ds = s.eval_dir / "datasets"

    def do_rebuild() -> None:
        typer.echo("Belgeler değişti: parse → graph → index")
        parse(only="", verbose=False)
        graph(no_db=False, verbose=False)
        index(strategy="article", embedder="", all_variants=False, verbose=False)

    def evaluate() -> dict[str, Any]:
        retriever = build_retriever(s)
        out: dict[str, Any] = {}
        smoke = load_jsonl(ds / "smoke_20.jsonl")
        out["duman_getirme"] = evaluate_retrieval(retriever, smoke)["summary"]
        qa = [i for i in load_eval_items(s) if i["alt_kume"] != "duman"]
        if max_items:
            qa = qa[:max_items]
        if qa:
            out["veri_seti_getirme"] = evaluate_retrieval(retriever, qa)["summary"]
        if not no_answer:
            from mevzuatai.generation.answer import AnswerService, GenerationConfig
            from mevzuatai.generation.llm import build_llm

            svc = AnswerService(retriever, build_llm(s), GenerationConfig(verify=True))
            na = load_jsonl(ds / "smoke_unanswerable_5.jsonl")
            out["duman_cevap"] = evaluate_answers(svc, smoke, na)["summary"]
        return out

    res = run_regression(
        s.manifest_path,
        s.eval_dir / "results" / "regression_state.json",
        s.eval_dir / "results",
        evaluate,
        rebuild=do_rebuild if rebuild else None,
        force=force,
        tolerance=tolerance,
    )
    if not res.ran:
        typer.echo("Manifest değişmedi; regresyon değerlendirmesi gerekmiyor (--force ile zorla).")
        return
    for r in res.rows:
        mark = "⚠️" if r["gerileme"] else "✔"
        prev = "—" if r["onceki"] is None else f"{r['onceki']:.3f}"
        typer.echo(f"{mark} {r['metrik']}: {prev} → {r['simdi']:.3f}")
    typer.echo(f"Rapor: {Path(res.out_dir or '') / 'report.md'}")
    if res.regressed:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
