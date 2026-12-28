"""Fırat sorularında üniversite kurallarının puanlarını ve modelin kural seçimini kaydeder (D-035).

Cevap yöntemini ölçmek yerine, yöntemi seçmek için gereken bütün ham veriyi bir kez toplar; ayarlar sonra bu kayıttan
hesaplanır. Yarıda kesilirse kaldığı yerden sürer. Kullanım: bash scripts/firat_kayit.sh
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from mevzuatai.core.config import get_settings
from mevzuatai.core.interfaces import ChatMessage
from mevzuatai.eval.answer_eval import _ask_args
from mevzuatai.eval.retrieval_eval import load_jsonl
from mevzuatai.generation.answer import AnswerService, GenerationConfig, citation_label
from mevzuatai.generation.llm import build_llm
from mevzuatai.generation.prompts import CHOOSE_SYSTEM, CHOOSE_TEMPLATE
from mevzuatai.retrieval import retriever as rt
from mevzuatai.retrieval.factory import build_retriever, default_config
from mevzuatai.retrieval.quotes import QuoteUnit

SETS = [
    "firat_20", "firat_ayrilmis_20", "firat_ayrilmis2_20", "firat_senato_10", "firat_yonerge_14",
    "firat_yonerge_ayrilmis_12", "firat_ayrilmis3_30", "firat_cevapsiz_5", "firat_ayrilmis_cevapsiz_8",
    "firat_ayrilmis2_cevapsiz_8", "firat_ayrilmis3_cevapsiz_6",
]  # fmt: skip
ARTICLES = 10  # local articles whose rules are scored (the system uses fewer)
PICK_FROM = 8
Rules = dict[str, list[tuple[float, QuoteUnit]]]


def main(out: Path) -> None:
    s = get_settings()
    rt.QUOTED_ARTICLES = ARTICLES
    ret = build_retriever(s, default_config(s))
    llm = build_llm(s)
    # quote=False: the model writes the answer, for questions no rule fits well
    written = AnswerService(ret, llm, GenerationConfig(quote=False))
    picker = AnswerService(
        ret, llm, GenerationConfig(min_rerank_score=0.05, rule_candidates=PICK_FROM)
    )
    score_rules = ret._score_rules
    calls: list[tuple[str, Rules]] = []

    def recorded(query: str, articles: list[str]) -> Rules:
        res = score_rules(query, articles)
        calls.append((query, res))
        return res

    ret._score_rules = recorded  # type: ignore[method-assign]
    done = {json.loads(x)["id"] for x in out.open(encoding="utf-8")} if out.exists() else set()
    items = [(n, it) for n in SETS for it in load_jsonl(s.eval_dir / "datasets" / f"{n}.jsonl")]
    t0, new = time.time(), 0
    for k, (name, it) in enumerate(items, 1):
        if it["id"] in done:
            continue
        calls.clear()
        filters, profile = _ask_args(it)
        q = it["soru"]
        res = written._retrieve(q, filters)
        plain = ret.synonyms.standardize(q)[0] if ret.synonyms else q
        local = next((r for _, r in calls if any(ret._is_local(a) for a in r)), {})
        national = next(
            (r for _, r in reversed(calls) if r and not any(ret._is_local(a) for a in r)), {}
        )
        base = {(a, u): x for a, r in score_rules(plain, list(local)).items() for x, u in r}
        row: dict[str, Any] = {
            "id": it["id"], "set": name, "soru": q, "genis_sorgu": res.expanded_query,
            "madde_puanlari": res.debug.get("article_scores"),
            "yerel": sorted(([round(x, 4), round(base[(a, u)], 4), a, u.para, u.text]
                             for a, r in local.items() for x, u in r), key=lambda r: -r[0]),
            "ulusal": sorted(([round(x, 4), a, u.para, u.text[:400]]
                              for a, r in national.items() for x, u in r), key=lambda r: -r[0])[:12],
        }  # fmt: skip
        quotes = []
        for a, r in local.items():
            hit = ret.registry.get(a)
            assert hit is not None
            quotes += [(rt.RetrievedArticle(hit[1], hit[0], x), x, u) for x, u in r]
        quotes.sort(key=lambda r: -r[1])
        best = quotes[0][1] if quotes else 0.0
        cands = picker._candidates(quotes)
        if best >= 0.3 and cands:
            listing = "\n\n".join(
                f"{n}. [{citation_label(r, u.para)}" + (f" – {r.article.title}" if r.article.title else "") + f"] {u.text}"
                for n, (r, _, u) in enumerate(cands, 1)
            )  # fmt: skip
            try:
                row["secim_ham"] = llm.complete(
                    [ChatMessage("system", CHOOSE_SYSTEM),
                     ChatMessage("user", CHOOSE_TEMPLATE.format(rules=listing, question=q))],
                    temperature=0.0, max_tokens=40, json_mode=True,
                )  # fmt: skip
            except Exception as e:
                row["secim_ham"] = f"HATA {e}"
            row["adaylar"] = [[r.article.id, u.para, round(x, 4), u.text] for r, x, u in cands]
        if best < 0.6:
            a = written.answer(q, filters, profile, retrieval=res)
            row["yazili"] = {
                "cevap": a.answer,
                "bulunamadi": a.not_found,
                "atif": a.cited,
                "ham": a.raw_answer,
            }
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        new += 1
        left = (time.time() - t0) / new * (len(items) - k)
        print(f"{k}/{len(items)} {it['id']}  (kalan yaklaşık {left / 60:.0f} dk)", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
