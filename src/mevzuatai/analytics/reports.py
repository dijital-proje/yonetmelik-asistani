"""M7 dashboards computed from real query logs and feedback."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mevzuatai.db import Feedback, QueryLog


def dashboard(
    s: Session,
    article_titles: dict[str, str],
    manifest_path: Path | None = None,
    days: int = 30,
    limit: int = 10,
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    logs = list(s.scalars(select(QueryLog).where(QueryLog.created_at >= since)))
    fbs = list(s.scalars(select(Feedback)))
    fb_by_q: dict[int, list[Feedback]] = defaultdict(list)
    for f in fbs:
        fb_by_q[f.query_id].append(f)

    topics = Counter(q.topic for q in logs if q.topic and not q.not_found)
    cited = Counter(a for q in logs for a in (q.cited or []))

    # "Confusing" articles: cited in answers that got negative feedback, were flagged as wrong
    # source, or had low confidence. Score = problems / times cited.
    problems: Counter[str] = Counter()
    for q in logs:
        bad = any(f.rating < 0 or f.wrong_source for f in fb_by_q.get(q.id, []))
        if bad or q.confidence < 0.5:
            for a in q.cited or []:
                problems[a] += 1
    ranked = sorted(
        ((a, n, round(n / cited[a], 2) if cited[a] else 1.0) for a, n in problems.items()),
        key=lambda x: (-x[1], -x[2]),
    )[:limit]
    confusing = [
        {
            "article_id": a,
            "title": article_titles.get(a, a),
            "problems": n,
            "cited": cited[a],
            "ratio": r,
        }
        for a, n, r in ranked
    ]

    low_rated = [
        {"query_id": q.id, "question": q.question, "answer": q.answer[:300], "confidence": q.confidence,
         "feedback": [{"rating": f.rating, "wrong_source": f.wrong_source, "comment": f.comment,
                       "id": f.id, "status": f.status} for f in fb_by_q[q.id]]}
        for q in sorted(logs, key=lambda x: x.created_at, reverse=True)
        if any(f.rating < 0 or f.wrong_source for f in fb_by_q.get(q.id, []))
    ][:limit]  # fmt: skip

    per_day: Counter[str] = Counter(q.created_at.date().isoformat() for q in logs)
    pos = sum(1 for f in fbs if f.rating > 0)
    neg = sum(1 for f in fbs if f.rating < 0)

    return {
        "window_days": days,
        "totals": {
            "questions": len(logs),
            "not_found": sum(1 for q in logs if q.not_found),
            "conflicts": sum(1 for q in logs if q.conflict),
            "avg_confidence": round(sum(q.confidence for q in logs) / len(logs), 3)
            if logs
            else None,
            "avg_latency_ms": int(sum(q.latency_ms for q in logs) / len(logs)) if logs else None,
            "feedback_positive": pos,
            "feedback_negative": neg,
        },
        "per_day": sorted(per_day.items()),
        "top_topics": [{"topic": t, "count": c} for t, c in topics.most_common(limit)],
        "top_articles": [
            {"article_id": a, "title": article_titles.get(a, a), "count": c}
            for a, c in cited.most_common(limit)
        ],
        "unanswered": [
            {"query_id": q.id, "question": q.question, "at": q.created_at.isoformat()}
            for q in sorted(logs, key=lambda x: x.created_at, reverse=True)
            if q.not_found
        ][:limit],
        "low_rated": low_rated,
        "confusing_articles": confusing,
        "conflicts": [
            {"query_id": q.id, "question": q.question, "cited": q.cited} for q in logs if q.conflict
        ][:limit],
        "changed_documents": changed_documents(manifest_path) if manifest_path else [],
    }


def changed_documents(manifest_path: Path) -> list[dict[str, Any]]:
    """Documents with more than one downloaded version (sha256 changed)."""
    out: list[dict[str, Any]] = []
    if not manifest_path.exists():
        return out
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if int(e.get("version", 0)) > 1:
            out.append(
                {
                    "id": e["id"],
                    "title": e["title"],
                    "version": e["version"],
                    "downloaded_at": e.get("downloaded_at"),
                }
            )
    return out
