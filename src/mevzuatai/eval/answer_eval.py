"""Answer-level smoke evaluation: grounded answers and correct refusals."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mevzuatai.generation.answer import AnswerService


def evaluate_answers(
    svc: AnswerService,
    answerable: list[dict[str, Any]],
    unanswerable: list[dict[str, Any]],
    on_row: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Answerable items must be cited and not 'not found'; unanswerable ones must be 'not found'."""
    rows: list[dict[str, Any]] = []
    for kind, items in (("cevaplanabilir", answerable), ("cevapsiz", unanswerable)):
        for it in items:
            a = svc.answer(it["soru"])
            gold = set(it.get("kaynak_maddeler", []))
            ok = (not a.not_found and bool(a.cited)) if kind == "cevaplanabilir" else a.not_found
            row = {"id": it["id"], "tur": kind, "basarili": ok,
                   "gold_cited": bool(gold & set(a.cited)), **a.to_dict()}  # fmt: skip
            rows.append(row)
            if on_row:
                on_row(row)
    return {"rows": rows, "summary": summarize_answers(rows)}


def summarize_answers(rows: list[dict[str, Any]]) -> dict[str, float]:
    ans = [r for r in rows if r["tur"] == "cevaplanabilir"]
    na = [r for r in rows if r["tur"] == "cevapsiz"]

    def ratio(xs: list[dict[str, Any]], key: str) -> float:
        return sum(bool(r[key]) for r in xs) / len(xs) if xs else 0.0

    return {
        "kaynakli_oran": ratio(ans, "basarili"),
        "altin_atif_oran": ratio(ans, "gold_cited"),
        "bulunamadi_oran": ratio(na, "basarili"),
        "n_cevaplanabilir": float(len(ans)),
        "n_cevapsiz": float(len(na)),
    }
