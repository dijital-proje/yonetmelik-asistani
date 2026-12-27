"""AR-6: does an answerability judge refuse unanswerable questions that pass the threshold?

Protocol (D-033): the judge prompt is developed on the *development* split only (the 54
unanswerable questions used to choose the threshold and answerable questions already seen
in earlier runs). The *test* split is run once, after the prompt is frozen:

- `cevaplanabilirlik_test.jsonl`: 25 near-miss questions (pass the 0.40 threshold, no answer in
  the corpus), 37 clearly out-of-scope ones, 9 answerable controls written in the same round;
- 60 answerable questions of the main set never seen in a development run.

Every question is retrieved once and answered once by the current system; the judge is asked
once. The variants differ only in which of these decisions refuse, so they are paired.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any

from mevzuatai.core.config import Settings
from mevzuatai.eval.experiments import (
    Run,
    _ensure_index,
    _seen_ids,
    data_fingerprint,
    load_eval_items,
    stratified_sample,
)
from mevzuatai.eval.metrics import recall_at_k
from mevzuatai.eval.retrieval_eval import load_jsonl
from mevzuatai.eval.stats import paired_bootstrap, wilson
from mevzuatai.retrieval.factory import build_retriever, default_config
from mevzuatai.retrieval.retriever import ArticleRegistry

log = logging.getLogger(__name__)

VARIANTS = ("eşik 0,40 (mevcut)", "+ LLM denetimi", "+ LLM denetimi + kanıt")
N_MAIN = 60


def _group(it: dict[str, Any]) -> str:
    if it.get("kaynak_maddeler"):
        return "cevaplanabilir · kontrol" if it["id"].startswith("cb-") else "cevaplanabilir · ana set"
    return f"cevapsız · {it.get('zorluk') or 'eski'}"


def split_items(settings: Settings, split: str) -> list[dict[str, Any]]:
    ds = settings.eval_dir / "datasets"
    seen = _seen_ids(settings)
    main = [i for i in load_eval_items(settings) if i.get("kaynak_maddeler")]
    if split == "test":
        items = load_jsonl(ds / "cevaplanabilirlik_test.jsonl")
        items += stratified_sample([i for i in main if i["id"] not in seen], N_MAIN)
    elif split == "gelistirme":
        items = load_jsonl(ds / "ulusal_cevapsiz_54.jsonl")
        items += stratified_sample([i for i in main if i["id"] in seen], 40)
    else:
        raise ValueError(f"bilinmeyen bölüm: {split}")
    return items


def refused(rec: dict[str, Any], variant: str, threshold: float) -> bool:
    if rec["puan"] < threshold or rec["bulunamadi"]:
        return True
    if variant == VARIANTS[1]:
        return not rec["iddia"]
    if variant == VARIANTS[2]:
        return not (rec["iddia"] and rec["kanit_bulundu"])
    return False


def ar6(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, split: str = "test"
) -> Path:
    from mevzuatai.generation.answer import AnswerService, GenerationConfig, best_rerank_score
    from mevzuatai.generation.answerability import EvidenceJudge
    from mevzuatai.generation.llm import build_llm

    cfg = default_config(settings)
    gen = GenerationConfig()
    config: dict[str, Any] = {
        "deney": "AR-6 cevaplanabilirlik", "bolum": split, "esik": gen.min_rerank_score,
        "veri": data_fingerprint(items), "belge": len(registry.documents), "llm": settings.llm_model,
    }  # fmt: skip
    run = Run(settings, f"ar6_cevaplanabilirlik{'' if split == 'test' else '_' + split}", config)
    _ensure_index(settings, cfg)
    retr = build_retriever(settings, cfg, registry)
    llm = build_llm(settings)
    svc = AnswerService(retr, llm, gen)
    judge = EvidenceJudge(llm, require_evidence=True)
    recs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for n, it in enumerate(items, 1):
        rec = run.cached(it["id"])
        if rec is None:
            ref = it.get("referans_tarihi")
            filters = {"ref_date": date.fromisoformat(ref)} if ref else None
            res = retr.retrieve(it["soru"], filters)
            gold = it.get("kaynak_maddeler") or []
            rec = {"puan": best_rerank_score(res), "bulunamadi": None, "iddia": None,
                   "kanit_bulundu": None, "kanit": None, "cevap": None, "atiflar": [],
                   "recall@5": recall_at_k([a.article.id for a in res.articles], gold, 5) if gold else None}  # fmt: skip
            if rec["puan"] >= gen.min_rerank_score:
                search = sorted((a for a in res.articles if a.via == "search"), key=lambda a: -a.score)
                v = judge.judge(it["soru"], search)
                a = svc.answer(it["soru"], filters, retrieval=res)
                rec |= {"iddia": v.claimed, "kanit_bulundu": v.evidence_found, "kanit": v.evidence,
                        "kaynak": v.source, "bulunamadi": a.not_found, "cevap": a.answer,
                        "atiflar": a.cited, "guven": a.confidence}  # fmt: skip
            run.raw({"id": it["id"], "soru": it["soru"], "grup": _group(it), "altin": gold, **rec})
            run.cache(it["id"], rec)
        if n % 20 == 0:
            log.info("%d / %d soru", n, len(items))
        recs.append((it, rec))

    groups = sorted({_group(it) for it, _ in recs})
    thr = gen.min_rerank_score
    for variant in VARIANTS:
        for g in groups:
            sub = [(it, r) for it, r in recs if _group(it) == g]
            ref = [refused(r, variant, thr) for _, r in sub]
            k = sum(ref)
            lo, hi = wilson(k, len(ref))
            answered = [(it, r) for (it, r), x in zip(sub, ref, strict=True) if not x]
            gold_hit = [
                any(c in it["kaynak_maddeler"] for c in r["atiflar"])
                for it, r in answered
                if it.get("kaynak_maddeler")
            ]
            run.add(
                {
                    "varyant": variant,
                    "grup": g,
                    "n": len(ref),
                    "esigi_gecen": sum(r["puan"] >= thr for _, r in sub),
                    "reddedilen": k,
                    "ret_orani": k / len(ref) if ref else None,
                    "ret_%95_GA": f"[{lo:.2f}; {hi:.2f}]",
                    "altin_atif": mean(gold_hit) if gold_hit else None,
                }
            )
    # Paired differences against the current system, per group.
    for variant in VARIANTS[1:]:
        for g in groups:
            grp = [r for it, r in recs if _group(it) == g]
            base = [float(refused(r, VARIANTS[0], thr)) for r in grp]
            new = [float(refused(r, variant, thr)) for r in grp]
            d, lo, hi = paired_bootstrap(base, new)
            run.add({"varyant": f"fark: {variant}", "grup": g, "n": len(grp),
                     "ret_orani": d, "ret_%95_GA": f"[{lo:+.2f}; {hi:+.2f}]"})  # fmt: skip
    notes = (
        f"Bölüm: **{split}**. `ret_orani` cevapsız gruplarda yüksek, cevaplanabilir gruplarda düşük olmalıdır. "
        "Her soru bir kez getirildi, bir kez mevcut sistemle cevaplandı ve denetleyiciye bir kez soruldu; varyantlar "
        "aynı kayıtlardan hesaplanır (eşleştirilmiş). **zor** = 0,40 eşiğini geçen ama korpusta cevabı olmayan sorular; "
        "**kolay** = eşiğin zaten reddettiği kapsam dışı sorular. Etiketler yapay zekâ etiketidir (insan doğrulaması yok). "
        "Güven aralıkları: oranlar için Wilson, farklar için eşleştirilmiş bootstrap (10 000 yeniden örnekleme). "
        "`fark` satırlarında `ret_orani`, mevcut sisteme göre ret oranındaki değişimdir."
    )
    return run.finish("AR-6 · Cevaplanabilirlik denetimi", notes)


def run_ar6(settings: Settings, split: str) -> Path:
    from mevzuatai.parse.pipeline import load_parsed

    registry = ArticleRegistry(load_parsed(settings))
    return ar6(settings, split_items(settings, split), registry, split)
