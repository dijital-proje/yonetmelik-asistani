"""Anonymous query logging (KVKK: personal data is masked before storage)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from mevzuatai.db import QueryLog
from mevzuatai.generation.pii import mask_pii

if TYPE_CHECKING:
    from mevzuatai.api.services import Services
    from mevzuatai.generation.answer import Answer

log = logging.getLogger(__name__)


def log_query(
    svc: Services,
    question: str,
    filters: dict[str, Any],
    answer: Answer | dict[str, Any],
    latency_ms: int,
) -> int | None:
    a = answer if isinstance(answer, dict) else answer.to_dict()
    retrieved = [s["article_id"] for s in a.get("sources", [])]
    try:
        with svc.db() as s, s.begin():
            row = QueryLog(
                question=mask_pii(question),
                filters={k: v for k, v in filters.items() if v is not None and k != "ref_date"},
                retrieved=retrieved,
                cited=a.get("cited", []),
                answer=mask_pii(a.get("answer", "")),
                confidence=float(a.get("confidence", 0.0)),
                not_found=bool(a.get("not_found")),
                conflict=bool(a.get("conflict")),
                latency_ms=latency_ms,
                llm=a.get("llm", ""),
                topic=_topic(retrieved, svc),
            )
            s.add(row)
            s.flush()
            return int(row.id)
    except Exception as e:  # logging must not break answering
        log.warning("Soru logu yazılamadı: %s", e)
        return None


def _topic(retrieved: list[str], svc: Services) -> str | None:
    """Coarse topic = the top retrieved article (used by the admin dashboard).

    The label names the document and article number, so same-titled articles of different
    documents (e.g. "Süre", "Tanımlar") are counted as separate topics.
    """
    for aid in retrieved:
        hit = svc.registry.articles.get(aid)
        if hit:
            doc, art = hit
            label = f"{doc.short_name or doc.title}, md. {art.display_number}"
            if art.title:
                label += f" – {art.title}"
            # topic column is VARCHAR(100): cut at a word boundary and mark the cut
            return label if len(label) <= 100 else label[:99].rsplit(" ", 1)[0] + "…"
    return None
