"""Evaluate a Retriever on a jsonl dataset (fields: id, soru, kaynak_maddeler, referans_tarihi?)."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any

from mevzuatai.eval.metrics import first_hit_rank, hit_at_k, mrr, ndcg_at_k, recall_at_k
from mevzuatai.retrieval.retriever import Retriever

KS = (1, 3, 5, 10)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def evaluate_retrieval(
    retriever: Retriever, items: list[dict[str, Any]], use_ref_date: bool = True
) -> dict[str, Any]:
    rows = []
    for it in items:
        if not it.get("kaynak_maddeler"):
            continue
        filters: dict[str, Any] = {}
        if use_ref_date and it.get("referans_tarihi"):
            filters["ref_date"] = date.fromisoformat(it["referans_tarihi"])
        t0 = time.time()
        res = retriever.retrieve(it["soru"], filters or None)
        ranked = [r.article.id for r in res.articles]
        rel = it["kaynak_maddeler"]
        rows.append(
            {
                "id": it["id"],
                "soru": it["soru"],
                "beklenen": rel,
                "getirilen": ranked[:10],
                "ilk_isabet": first_hit_rank(ranked, rel),
                **{f"hit@{k}": hit_at_k(ranked, rel, k) for k in KS},
                **{f"recall@{k}": recall_at_k(ranked, rel, k) for k in KS},
                "mrr": mrr(ranked, rel),
                "ndcg@10": ndcg_at_k(ranked, rel, 10),
                "ms": int((time.time() - t0) * 1000),
            }
        )
    summary = (
        {
            "n": len(rows),
            **{f"hit@{k}": mean(r[f"hit@{k}"] for r in rows) for k in KS},
            **{f"recall@{k}": mean(r[f"recall@{k}"] for r in rows) for k in KS},
            "mrr": mean(r["mrr"] for r in rows),
            "ndcg@10": mean(r["ndcg@10"] for r in rows),
            "ms_mean": mean(r["ms"] for r in rows),
        }
        if rows
        else {"n": 0}
    )
    return {"summary": summary, "rows": rows}
