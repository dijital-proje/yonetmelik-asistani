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
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """M1: kaynakları keşfet, indir, manifest'i güncelle."""
    from mevzuatai.core.config import get_settings
    from mevzuatai.ingest.pipeline import run_ingest

    _setup_logging(verbose)
    report = run_ingest(get_settings(), limit=limit or None)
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


if __name__ == "__main__":
    app()
