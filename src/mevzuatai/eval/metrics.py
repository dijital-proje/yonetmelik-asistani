"""Retrieval metrics (binary relevance, article level)."""

from __future__ import annotations

import math
from collections.abc import Sequence


def _base_article(aid: str) -> str:
    # Duplicate-number articles ("...:mdG30~2") count as the same article for relevance.
    return aid.split("~")[0]


def _matches(aid: str, rel: str) -> bool:
    """`rel` is an article id, or `doc:<document_id>` meaning any article of that document."""
    if rel.startswith("doc:"):
        return aid.startswith(rel[4:] + ":")
    return _base_article(aid) == _base_article(rel)


def first_hit_rank(ranked: Sequence[str], relevant: Sequence[str]) -> int | None:
    for i, aid in enumerate(ranked, 1):
        if any(_matches(aid, r) for r in relevant):
            return i
    return None


def recall_at_k(ranked: Sequence[str], relevant: Sequence[str], k: int) -> float:
    """Fraction of relevant items (articles or whole documents) found in the top k."""
    if not relevant:
        return 0.0
    found = sum(1 for r in relevant if any(_matches(a, r) for a in ranked[:k]))
    return found / len(relevant)


def hit_at_k(ranked: Sequence[str], relevant: Sequence[str], k: int) -> float:
    """1 if any relevant article is in the top k (smoke-test criterion)."""
    r = first_hit_rank(ranked, relevant)
    return 1.0 if r is not None and r <= k else 0.0


def mrr(ranked: Sequence[str], relevant: Sequence[str]) -> float:
    r = first_hit_rank(ranked, relevant)
    return 1.0 / r if r else 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: Sequence[str], k: int) -> float:
    if not relevant:
        return 0.0
    seen: set[str] = set()
    dcg = 0.0
    for i, aid in enumerate(ranked[:k], 1):
        hit = next((r for r in relevant if _matches(aid, r)), None)
        if hit is not None and hit not in seen:
            dcg += 1.0 / math.log2(i + 1)
            seen.add(hit)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(set(relevant)), k) + 1))
    return dcg / ideal if ideal else 0.0
