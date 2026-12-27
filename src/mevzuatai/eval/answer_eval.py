"""Answer-level smoke evaluation: grounded answers and correct refusals."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from mevzuatai.core.models import UNIVERSITY_LAYER
from mevzuatai.core.text import fold
from mevzuatai.generation.answer import AnswerService


def _ask_args(it: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Optional fields: universite, giris_yili, program (the choices on the question form)."""
    filters = {"university": it["universite"]} if it.get("universite") else {}
    profile = {
        k: it[f] for k, f in (("entry_year", "giris_yili"), ("level", "program")) if it.get(f)
    }
    return filters, profile


def has_expected(answer: str, expected: list[list[str]]) -> bool:
    """Every group needs one of its alternatives in the answer, as whole words ("x*" = prefix).
    Citations are ignored: their article numbers are not the answer."""
    a = fold(re.sub(r"\[[^\]]*\]", " ", answer))

    def found(alt: str) -> bool:
        end = "" if alt.endswith("*") else r"(?![a-z0-9])"
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(fold(alt.rstrip('*')))}{end}", a))

    return all(any(found(x) for x in group) for group in expected)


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
            filters, profile = _ask_args(it)
            a = svc.answer(it["soru"], filters, profile)
            gold = set(it.get("kaynak_maddeler", []))
            ok = (not a.not_found and bool(a.cited)) if kind == "cevaplanabilir" else a.not_found
            row = {"id": it["id"], "tur": kind, "basarili": ok,
                   "gold_cited": bool(gold & set(a.cited)), **a.to_dict()}  # fmt: skip
            if it.get("beklenen_ifadeler"):
                row["icerik_dogru"] = not a.not_found and has_expected(
                    a.answer, it["beklenen_ifadeler"]
                )
            row["yabanci_kaynak"] = any(
                s.get("layer", 0) >= UNIVERSITY_LAYER
                and s.get("institution") != it.get("universite")
                for s in a.sources
            )
            if choice := a.retrieval_debug.get("rule_choice"):
                row["kural_secimi"] = choice
            if rules := a.retrieval_debug.get("university_rules"):
                row["universite_kurallari"] = rules
            rows.append(row)
            if on_row:
                on_row(row)
    return {"rows": rows, "summary": summarize_answers(rows)}


def summarize_answers(rows: list[dict[str, Any]]) -> dict[str, float]:
    ans = [r for r in rows if r["tur"] == "cevaplanabilir"]
    na = [r for r in rows if r["tur"] == "cevapsiz"]

    def ratio(xs: list[dict[str, Any]], key: str) -> float:
        return sum(bool(r[key]) for r in xs) / len(xs) if xs else 0.0

    out = {
        "kaynakli_oran": ratio(ans, "basarili"),
        "altin_atif_oran": ratio(ans, "gold_cited"),
        "bulunamadi_oran": ratio(na, "basarili"),
        "n_cevaplanabilir": float(len(ans)),
        "n_cevapsiz": float(len(na)),
    }
    if checked := [r for r in ans if "icerik_dogru" in r]:
        out["icerik_oran"] = ratio(checked, "icerik_dogru")
        out["yabanci_kaynak"] = float(sum(bool(r.get("yabanci_kaynak")) for r in rows))
    return out
