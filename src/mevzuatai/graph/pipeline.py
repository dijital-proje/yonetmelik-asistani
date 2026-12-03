"""M3 orchestration: parsed docs -> citation/amendment edges -> graph store + sample + report."""

from __future__ import annotations

import csv
import json
import logging
import random
from collections import Counter
from pathlib import Path
from typing import Any

from mevzuatai.core.config import Settings
from mevzuatai.core.interfaces import GraphStore
from mevzuatai.core.models import Edge, EdgeType, ParsedDocument
from mevzuatai.graph.citations import DocumentIndex, amendment_edges, citation_edges
from mevzuatai.graph.store import InMemoryGraphStore, PostgresGraphStore
from mevzuatai.parse.pipeline import load_parsed

log = logging.getLogger(__name__)

SAMPLE_SIZE = 50
SAMPLE_SEED = 20261203


def graph_path(settings: Settings) -> Path:
    return settings.data_dir / "graph" / "edges.jsonl"


def load_graph(settings: Settings) -> InMemoryGraphStore:
    return InMemoryGraphStore(graph_path(settings))


def build_edges(docs: list[ParsedDocument]) -> tuple[list[Edge], list[dict[str, str]]]:
    index = DocumentIndex(docs)
    edges: list[Edge] = []
    unresolved: list[dict[str, str]] = []
    for d in docs:
        e, u = citation_edges(d, index)
        edges += e
        unresolved += [{"source": c.source, "raw": c.raw, "hint": c.hint} for c in u]
        edges += amendment_edges(d)
    return edges, unresolved


def run_graph(settings: Settings, use_postgres: bool = True) -> dict[str, Any]:
    docs = load_parsed(settings)
    edges, unresolved = build_edges(docs)
    mem = InMemoryGraphStore(graph_path(settings))
    mem.clear()
    mem.add_edges(edges)
    mem.save()
    pg_status = "atlandı"
    if use_postgres:
        try:
            pg: GraphStore = PostgresGraphStore(settings.database_url)
            pg.clear()
            pg.add_edges(edges)
            pg_status = f"{len(edges)} kenar yazıldı"
        except Exception as e:  # DB is optional for offline runs
            pg_status = f"yazılamadı ({type(e).__name__})"
            log.warning("PostgreSQL'e yazılamadı: %s", e)

    cite = [e for e in edges if e.edge_type in (EdgeType.ATIF_YAPAR, EdgeType.DAYANAGIDIR)]
    resolved = [e for e in cite if e.target]
    stats = {
        "edges": len(edges),
        "by_type": dict(Counter(e.edge_type.value for e in edges)),
        "citations": len(cite),
        "resolved": len(resolved),
        "unresolved": len(cite) - len(resolved),
        "postgres": pg_status,
    }
    (settings.data_dir / "graph" / "unresolved.jsonl").write_text(
        "\n".join(json.dumps(u, ensure_ascii=False) for u in unresolved) + "\n",
        encoding="utf-8",
    )
    write_sample(settings, cite, docs)
    # Second, independent sample drawn after the fixes found in the first review (M3 report).
    write_sample(settings, cite, docs, "citation_sample_50_v2.csv", SAMPLE_SEED + 1)
    return stats


def write_sample(
    settings: Settings,
    cite: list[Edge],
    docs: list[ParsedDocument],
    name: str = "citation_sample_50.csv",
    seed: int = SAMPLE_SEED,
) -> Path:
    """Random sample of citation edges for manual verification (eval/datasets)."""
    out = settings.eval_dir / "datasets" / name
    if out.exists():
        return out  # keep manual labels; delete the file to resample
    arts = {a.id: (d.document.short_name, a) for d in docs for a in d.articles}
    rng = random.Random(seed)
    sample = rng.sample(cite, min(SAMPLE_SIZE, len(cite)))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["no", "kaynak", "atif_metni", "cozulen_hedef", "hedef_baslik", "hedef_ipucu",
             "dogru_mu", "dogru_hedef", "not"]
        )  # fmt: skip
        for i, e in enumerate(sample, 1):
            tgt = arts.get(e.target or "")
            w.writerow(
                [
                    i,
                    e.source,
                    e.raw,
                    e.target or "",
                    f"{tgt[0]} md. {tgt[1].display_number} – {tgt[1].title or ''}" if tgt else "",
                    e.target_hint or "",
                    "",
                    "",
                    "",
                ]
            )
    return out
