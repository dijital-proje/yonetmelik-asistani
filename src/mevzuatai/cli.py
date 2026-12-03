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


if __name__ == "__main__":
    app()
