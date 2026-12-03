"""GraphStore implementations: in-memory (JSONL-persisted) and PostgreSQL edge table.

A Neo4j adapter can be added later behind the same Protocol (core.interfaces.GraphStore).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import delete, or_, select

from mevzuatai.core.models import Edge, EdgeType
from mevzuatai.db import EdgeRow, session_factory


class InMemoryGraphStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._edges: list[Edge] = []
        self._out: dict[str, list[Edge]] = defaultdict(list)
        self._in: dict[str, list[Edge]] = defaultdict(list)
        if path and path.exists():
            self.add_edges(
                [Edge.model_validate_json(x) for x in path.read_text("utf-8").splitlines() if x]
            )

    def add_edges(self, edges: Sequence[Edge]) -> None:
        for e in edges:
            self._edges.append(e)
            self._out[e.source].append(e)
            if e.target:
                self._in[e.target].append(e)

    def neighbors(
        self, node: str, edge_types: Sequence[EdgeType] | None = None, direction: str = "out"
    ) -> list[Edge]:
        pool: list[Edge] = []
        if direction in ("out", "both"):
            pool += self._out.get(node, [])
        if direction in ("in", "both"):
            pool += self._in.get(node, [])
        return [e for e in pool if edge_types is None or e.edge_type in edge_types]

    def all_edges(self) -> list[Edge]:
        return list(self._edges)

    def clear(self) -> None:
        self._edges.clear()
        self._out.clear()
        self._in.clear()

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                "\n".join(e.model_dump_json() for e in self._edges) + "\n", encoding="utf-8"
            )


class PostgresGraphStore:
    """Edge table in PostgreSQL (works with any SQLAlchemy URL)."""

    def __init__(self, database_url: str) -> None:
        self._session = session_factory(database_url)

    @staticmethod
    def _to_edge(r: EdgeRow) -> Edge:
        return Edge(
            source=r.source,
            target=r.target,
            edge_type=EdgeType(r.edge_type),
            method=r.method,
            confidence=r.confidence,
            raw=r.raw,
            target_hint=r.target_hint,
        )

    def add_edges(self, edges: Sequence[Edge]) -> None:
        with self._session() as s, s.begin():
            s.add_all(
                EdgeRow(
                    source=e.source,
                    target=e.target,
                    edge_type=e.edge_type.value,
                    method=e.method,
                    confidence=e.confidence,
                    raw=e.raw,
                    target_hint=e.target_hint,
                )
                for e in edges
            )

    def neighbors(
        self, node: str, edge_types: Sequence[EdgeType] | None = None, direction: str = "out"
    ) -> list[Edge]:
        conds = []
        if direction in ("out", "both"):
            conds.append(EdgeRow.source == node)
        if direction in ("in", "both"):
            conds.append(EdgeRow.target == node)
        q = select(EdgeRow).where(or_(*conds))
        if edge_types:
            q = q.where(EdgeRow.edge_type.in_([t.value for t in edge_types]))
        with self._session() as s:
            return [self._to_edge(r) for r in s.scalars(q)]

    def all_edges(self) -> list[Edge]:
        with self._session() as s:
            return [self._to_edge(r) for r in s.scalars(select(EdgeRow))]

    def clear(self) -> None:
        with self._session() as s, s.begin():
            s.execute(delete(EdgeRow))
