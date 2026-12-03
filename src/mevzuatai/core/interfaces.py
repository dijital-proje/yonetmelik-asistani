"""Swappable component interfaces (LLM, embedding, vector store, graph store, reranker)."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from mevzuatai.core.models import Edge, EdgeType


@dataclass
class ChatMessage:
    role: str  # system | user | assistant
    content: str


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str: ...

    def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> Iterator[str]: ...


@runtime_checkable
class Embedder(Protocol):
    name: str

    @property
    def dim(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


@dataclass
class SparseVector:
    indices: list[int]
    values: list[float]


@runtime_checkable
class SparseEncoder(Protocol):
    name: str

    def encode_documents(self, texts: Sequence[str]) -> list[SparseVector]: ...

    def encode_query(self, text: str) -> SparseVector: ...


@dataclass
class SearchHit:
    id: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class VectorStore(Protocol):
    def recreate(self, collection: str, dim: int) -> None: ...

    def upsert(
        self,
        collection: str,
        ids: Sequence[str],
        dense: Sequence[Sequence[float]] | None,
        sparse: Sequence[SparseVector] | None,
        payloads: Sequence[dict[str, Any]],
    ) -> None: ...

    def search_dense(
        self, collection: str, vector: Sequence[float], limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]: ...

    def search_sparse(
        self, collection: str, vector: SparseVector, limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]: ...


@runtime_checkable
class Reranker(Protocol):
    name: str

    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


@runtime_checkable
class GraphStore(Protocol):
    def add_edges(self, edges: Sequence[Edge]) -> None: ...

    def neighbors(
        self, node: str, edge_types: Sequence[EdgeType] | None = None, direction: str = "out"
    ) -> list[Edge]: ...

    def all_edges(self) -> list[Edge]: ...

    def clear(self) -> None: ...
