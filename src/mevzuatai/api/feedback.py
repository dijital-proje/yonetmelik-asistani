"""Student feedback endpoint (👍/👎, wrong source)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from mevzuatai.api.services import Services, get_services
from mevzuatai.db import Feedback, QueryLog
from mevzuatai.generation.pii import mask_pii

router = APIRouter(prefix="/api")


class FeedbackRequest(BaseModel):
    query_id: int
    rating: int = Field(ge=-1, le=1)
    wrong_source: bool = False
    comment: str | None = Field(default=None, max_length=1000)


@router.post("/feedback")
def feedback(req: FeedbackRequest, svc: Services = Depends(get_services)) -> dict[str, Any]:
    with svc.db() as s, s.begin():
        if s.get(QueryLog, req.query_id) is None:
            raise HTTPException(404, "Soru kaydı bulunamadı")
        fb = Feedback(
            query_id=req.query_id,
            rating=req.rating,
            wrong_source=req.wrong_source,
            comment=mask_pii(req.comment) if req.comment else None,
        )
        s.add(fb)
        s.flush()
        return {"id": fb.id, "status": "ok"}
