"""Qdrant implementation of the VectorStore protocol (named dense + sparse vectors)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from qdrant_client import QdrantClient, models

from mevzuatai.core.interfaces import SearchHit, SparseVector
from mevzuatai.core.models import UNIVERSITY_LAYER, DocType

DENSE = "dense"
SPARSE = "sparse"


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def build_filter(filters: dict[str, Any] | None) -> models.Filter | None:
    """Supported keys: layers (list[int]), institutions (list[str]), student_level (str),
    doc_types (list[str]), ref_date (int YYYYMMDD), exclude_repealed (bool), document_ids,
    university (str; "" = none): national documents plus those of this university only,
    include_newer (bool): do not hide documents that entered into force after ref_date."""
    if not filters:
        return None
    must: list[Any] = []
    must_not: list[Any] = []
    if v := filters.get("layers"):
        must.append(models.FieldCondition(key="layer", match=models.MatchAny(any=list(v))))
    if v := filters.get("institutions"):
        must.append(models.FieldCondition(key="institution", match=models.MatchAny(any=list(v))))
    if v := filters.get("doc_types"):
        must.append(models.FieldCondition(key="doc_type", match=models.MatchAny(any=list(v))))
    if v := filters.get("document_ids"):
        must.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=list(v))))
    if v := filters.get("student_level"):
        must.append(models.FieldCondition(key="student_levels", match=models.MatchValue(value=v)))
    if (uni := filters.get("university")) is not None:
        scope: list[Any] = [
            models.FieldCondition(key="layer", range=models.Range(lt=UNIVERSITY_LAYER))
        ]
        if uni:
            scope.append(
                models.FieldCondition(key="institution", match=models.MatchValue(value=uni))
            )
        must.append(models.Filter(should=scope))
    if v := filters.get("ref_date"):
        # In force at the reference date: the document had entered into force, and the article
        # had not been repealed before that date. (Only the current text exists, see D-009.)
        # A university replaces its regulation as a whole and the new one binds enrolled students,
        # so newer university documents are never hidden; the retriever flags them instead.
        if not filters.get("include_newer"):
            must.append(
                models.Filter(
                    should=[
                        models.IsEmptyCondition(is_empty=models.PayloadField(key="doc_effective")),
                        models.FieldCondition(key="doc_effective", range=models.Range(lte=v)),
                        models.FieldCondition(
                            key="layer", range=models.Range(gte=UNIVERSITY_LAYER)
                        ),
                        # The yearly fee decision applies to everyone enrolled that year.
                        models.FieldCondition(
                            key="doc_type", match=models.MatchValue(value=DocType.CB_KARARI.value)
                        ),
                    ]
                )
            )
        must_not.append(models.FieldCondition(key="valid_to", range=models.Range(lte=v)))
    if filters.get("exclude_repealed"):
        must_not.append(models.FieldCondition(key="repealed", match=models.MatchValue(value=True)))
    return models.Filter(must=must or None, must_not=must_not or None)


class QdrantVectorStore:
    def __init__(self, url: str, timeout: int = 60) -> None:
        self.client = QdrantClient(url=url, timeout=timeout)

    def recreate(self, collection: str, dim: int) -> None:
        if self.client.collection_exists(collection):
            self.client.delete_collection(collection)
        self.client.create_collection(
            collection,
            vectors_config={DENSE: models.VectorParams(size=dim, distance=models.Distance.COSINE)},
            sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )
        for key, schema in (
            ("layer", models.PayloadSchemaType.INTEGER),
            ("institution", models.PayloadSchemaType.KEYWORD),
            ("doc_type", models.PayloadSchemaType.KEYWORD),
            ("document_id", models.PayloadSchemaType.KEYWORD),
            ("student_levels", models.PayloadSchemaType.KEYWORD),
            ("doc_effective", models.PayloadSchemaType.INTEGER),
            ("valid_to", models.PayloadSchemaType.INTEGER),
            ("repealed", models.PayloadSchemaType.BOOL),
        ):
            self.client.create_payload_index(collection, key, schema)

    def exists(self, collection: str) -> bool:
        return bool(self.client.collection_exists(collection))

    def upsert(
        self,
        collection: str,
        ids: Sequence[str],
        dense: Sequence[Sequence[float]] | None,
        sparse: Sequence[SparseVector] | None,
        payloads: Sequence[dict[str, Any]],
    ) -> None:
        points = []
        for i, cid in enumerate(ids):
            vec: dict[str, Any] = {}
            if dense is not None:
                vec[DENSE] = list(dense[i])
            if sparse is not None:
                vec[SPARSE] = models.SparseVector(
                    indices=sparse[i].indices, values=sparse[i].values
                )
            points.append(
                models.PointStruct(
                    id=point_id(cid), vector=vec, payload={**payloads[i], "chunk_id": cid}
                )
            )
        for k in range(0, len(points), 128):
            self.client.upsert(collection, points=points[k : k + 128], wait=True)

    def _hits(self, res: Any) -> list[SearchHit]:
        return [
            SearchHit(id=p.payload["chunk_id"], score=float(p.score), payload=dict(p.payload))
            for p in res.points
        ]

    def search_dense(
        self, collection: str, vector: Sequence[float], limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]:
        res = self.client.query_points(
            collection,
            query=list(vector),
            using=DENSE,
            limit=limit,
            query_filter=build_filter(filters),
            with_payload=True,
        )
        return self._hits(res)

    def search_sparse(
        self, collection: str, vector: SparseVector, limit: int, filters: dict[str, Any] | None
    ) -> list[SearchHit]:
        if not vector.indices:
            return []
        res = self.client.query_points(
            collection,
            query=models.SparseVector(indices=vector.indices, values=vector.values),
            using=SPARSE,
            limit=limit,
            query_filter=build_filter(filters),
            with_payload=True,
        )
        return self._hits(res)
