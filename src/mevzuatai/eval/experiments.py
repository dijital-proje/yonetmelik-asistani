"""M10: reproducible experiment runner (`make eval EXP=<name>`).

Each run writes eval/results/<date>_<name>/ with config.json, raw.jsonl, metrics.csv,
metrics.md and plots. Results on draft (unverified) questions are always reported separately
from verified ones and labelled as such.

Runs are resumable: progress is appended to checkpoint.jsonl (finished metric rows, per-question
generation metrics, per-pair AR-4 predictions). An interrupted run (no metrics.md yet) with the
same config is continued in its own folder, so stopping with Ctrl+C loses at most the current
retrieval variant or the current answer.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import re
import time
from collections import Counter
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from mevzuatai.core.config import Settings
from mevzuatai.eval.metrics import recall_at_k
from mevzuatai.eval.retrieval_eval import evaluate_retrieval, load_jsonl
from mevzuatai.retrieval.factory import build_retriever, default_config
from mevzuatai.retrieval.retriever import ArticleRegistry, RetrievalConfig

log = logging.getLogger(__name__)

EXPERIMENTS = ("ar1", "ar2", "ar3", "ar4", "ar5", "ablation")
SAMPLING = "tabakali-v1"  # part of the run config: changing the sampling must not resume old runs
AR4_NUM_CTX = 16384  # both articles are sent in full; the longest pair is ~18,000 characters


# ----------------------------------------------------------------------------- datasets
def load_eval_items(settings: Settings, max_items: int | None = None) -> list[dict[str, Any]]:
    """Human-labelled set if present, else the AI-checked set, else drafts; plus the smoke set."""
    ds = settings.eval_dir / "datasets"
    items: list[dict[str, Any]] = []
    final, draft = ds / "tr_yokmevzuat_qa.jsonl", ds / "tr_yokmevzuat_qa_draft.jsonl"
    ai = ds / "tr_yokmevzuat_qa_yz.jsonl"
    main = next((p for p in (final, ai) if p.exists()), draft)
    for it in load_jsonl(main) if main.exists() else []:
        if it.get("dogrulandi"):
            it["alt_kume"] = "dogrulanmis"
        else:
            it["alt_kume"] = "yapay_zeka" if it.get("etiketleyen") == "yapay_zeka" else "taslak"
        items.append(it)
    for p in ("smoke_20.jsonl", "smoke_unanswerable_5.jsonl"):
        for it in load_jsonl(ds / p) if (ds / p).exists() else []:
            it["alt_kume"] = "duman"
            items.append(it)
    return items[:max_items] if max_items else items


def subsets(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        out.setdefault(it["alt_kume"], []).append(it)
    return out


def _stable_order(it: dict[str, Any]) -> str:
    return hashlib.sha256(str(it["id"]).encode()).hexdigest()


def stratified_sample(items: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """n items with question types ("tip") in proportion to their share (largest remainder).

    Within a type, items are taken in the order of a hash of their id: reproducible, independent
    of file order, and mostly the same questions after some drafts are rejected in labelling."""
    if n >= len(items):
        return list(items)
    if n <= 0:
        return []
    strata: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        strata.setdefault(str(it.get("tip")), []).append(it)
    quota = {t: n * len(sub) / len(items) for t, sub in strata.items()}
    take = {t: int(q) for t, q in quota.items()}
    for t in sorted(strata, key=lambda t: (take[t] - quota[t], t))[: n - sum(take.values())]:
        take[t] += 1
    return [it for t in sorted(strata) for it in sorted(strata[t], key=_stable_order)[: take[t]]]


def data_fingerprint(items: list[dict[str, Any]]) -> str:
    """Identifies the evaluated questions, so that a run is never resumed on a changed dataset."""
    keys = ("id", "soru", "kaynak_maddeler", "tip", "referans_tarihi", "alt_kume")
    blob = json.dumps([[it.get(k) for k in keys] for it in items], ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


# ----------------------------------------------------------------------------- output
class Run:
    def __init__(self, settings: Settings, name: str, config: dict[str, Any]) -> None:
        results = settings.eval_dir / "results"
        cfg_json = json.dumps(config, ensure_ascii=False, indent=1, default=str)
        resume = self._resumable(results, name, cfg_json)
        # Not resuming: start clean, even if a finished run of today already uses this folder.
        self.dir = resume or results / f"{datetime.now():%Y-%m-%d}_{name}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.rows: list[dict[str, Any]] = []
        self._items: dict[str, dict[str, Any]] = {}
        ckpt = self.dir / "checkpoint.jsonl"
        self.resumed = resume is not None
        for line in ckpt.read_text("utf-8").splitlines() if self.resumed else []:
            rec = json.loads(line)
            if rec["tur"] == "satir":
                self.rows.append(rec["satir"])
            else:
                self._items[rec["anahtar"]] = rec["deger"]
        if self.resumed:
            log.info(
                "Kaldığı yerden devam: %s (%d satır, %d kayıt)",
                self.dir.name,
                len(self.rows),
                len(self._items),
            )
        (self.dir / "config.json").write_text(cfg_json, "utf-8")
        self._ckpt = ckpt.open("a" if self.resumed else "w", encoding="utf-8")
        self._raw = (self.dir / "raw.jsonl").open("a" if self.resumed else "w", encoding="utf-8")

    @staticmethod
    def _resumable(results: Path, name: str, cfg_json: str) -> Path | None:
        """Latest unfinished folder of this experiment with an identical config."""
        for d in sorted(results.glob(f"*_{name}"), reverse=True):
            cfg = d / "config.json"
            if (d / "metrics.md").exists():
                return None  # the latest run finished: start a new one
            if (
                (d / "checkpoint.jsonl").exists()
                and cfg.exists()
                and cfg.read_text("utf-8") == cfg_json
            ):
                return d
        return None

    def _write_ckpt(self, rec: dict[str, Any]) -> None:
        self._ckpt.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self._ckpt.flush()

    def raw(self, rec: dict[str, Any]) -> None:
        self._raw.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self._raw.flush()

    def add(self, row: dict[str, Any]) -> None:
        self.rows.append(row)
        self._write_ckpt({"tur": "satir", "satir": row})
        log.info("%s", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()})

    def has_row(self, variant: str, subset: str | None = None) -> bool:
        return any(
            r.get("varyant") == variant and (subset is None or r.get("alt_kume") == subset)
            for r in self.rows
        )

    def cached(self, key: str) -> dict[str, Any] | None:
        return self._items.get(key)

    def cache(self, key: str, value: dict[str, Any]) -> None:
        self._items[key] = value
        self._write_ckpt({"tur": "kayit", "anahtar": key, "deger": value})

    def finish(self, title: str, notes: str = "", plot_metric: str | None = None) -> Path:
        self._raw.close()
        self._ckpt.close()
        if not self.rows:
            return self.dir
        cols = list(dict.fromkeys(k for r in self.rows for k in r))
        with (self.dir / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(self.rows)
        fmt = lambda v: f"{v:.3f}" if isinstance(v, float) else ("–" if v is None else str(v))  # noqa: E731
        md = [f"# {title}", "", notes, "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        md += ["| " + " | ".join(fmt(r.get(c)) for c in cols) + " |" for r in self.rows]
        (self.dir / "metrics.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        if plot_metric:
            self._plot(plot_metric)
        return self.dir

    def _plot(self, metric: str) -> None:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        rows = [r for r in self.rows if isinstance(r.get(metric), float)]
        if not rows:
            return
        labels = [f"{r.get('varyant', '')}\n{r.get('alt_kume', '')}" for r in rows]
        fig, ax = plt.subplots(figsize=(max(6, len(rows) * 0.9), 4))
        ax.bar(range(len(rows)), [r[metric] for r in rows], color="#4f46e5")
        ax.set_xticks(range(len(rows)), labels, rotation=45, ha="right", fontsize=8)
        ax.set_ylabel(metric)
        ax.set_ylim(0, 1)
        fig.tight_layout()
        fig.savefig(self.dir / f"{metric.replace('@', '_at_')}.png", dpi=150)
        plt.close(fig)


# ----------------------------------------------------------------------------- helpers
def _ensure_index(settings: Settings, cfg: RetrievalConfig) -> None:
    from mevzuatai.index.pipeline import build_index, collection_name
    from mevzuatai.index.qdrant_store import QdrantVectorStore

    if not QdrantVectorStore(settings.qdrant_url).exists(
        collection_name(cfg.strategy, cfg.embedder)
    ):
        log.info("İndeks yok, oluşturuluyor: %s / %s", cfg.strategy, cfg.embedder)
        build_index(settings, cfg.strategy, cfg.embedder)


def retrieval_rows(
    run: Run, settings: Settings, registry: ArticleRegistry, variant: str, cfg: RetrievalConfig,
    items: list[dict[str, Any]], use_ref_date: bool = True,
) -> None:  # fmt: skip
    answerable = [i for i in items if i.get("kaynak_maddeler")]
    todo = {n: sub for n, sub in subsets(answerable).items() if not run.has_row(variant, n)}
    if not todo:
        log.info("Atlandı (bitmiş): %s", variant)
        return
    _ensure_index(settings, cfg)
    retr = build_retriever(settings, cfg, registry)
    for name, sub in todo.items():
        res = evaluate_retrieval(retr, sub, use_ref_date=use_ref_date)
        for r in res["rows"]:
            run.raw({"varyant": variant, "alt_kume": name, **r})
        sm = res["summary"]
        run.add({"varyant": variant, "alt_kume": name, "n": sm["n"], "recall@1": sm["recall@1"], "recall@5": sm["recall@5"],
                 "recall@10": sm["recall@10"], "hit@5": sm["hit@5"], "mrr": sm["mrr"], "ndcg@10": sm["ndcg@10"],
                 "ms": sm["ms_mean"]})  # fmt: skip


def _base_cfg(settings: Settings) -> RetrievalConfig:
    cfg = default_config(settings)
    cfg.national_rules = False  # AR-1..AR-5 were measured on written answers (before D-028)
    return cfg


# ----------------------------------------------------------------------------- experiments
def ar1(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    base = _base_cfg(settings)
    run = Run(
        settings,
        "ar1_chunking",
        {
            "deney": "AR-1 bölütleme",
            "base": asdict(base),
            "n_gen": n_gen,
            "ornekleme": SAMPLING,
            "veri": data_fingerprint(items),
        },
    )
    for strat in ("fixed", "paragraph", "article"):
        retrieval_rows(run, settings, registry, strat, replace(base, strategy=strat), items)
    if n_gen:
        for strat in ("fixed", "paragraph", "article"):
            generation_rows(
                run,
                settings,
                registry,
                f"{strat} (üretim)",
                replace(base, strategy=strat),
                items,
                n_gen,
            )
    return run.finish("AR-1 · Bölütleme stratejisi", _notes(items), "recall@5")


def ar2(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    from mevzuatai.core.config import load_yaml

    base = replace(_base_cfg(settings), citation_expansion=False)
    embedders = [
        m["name"] for m in load_yaml("models.yaml", settings.config_dir)["embedding"]["options"]
    ]
    run = Run(
        settings,
        "ar2_embedding_search_rerank",
        {
            "deney": "AR-2",
            "embedders": embedders,
            "base": asdict(base),
            "veri": data_fingerprint(items),
        },
    )
    for emb in embedders:
        for search in ("dense", "hybrid"):
            for rr in (False, True):
                cfg = replace(base, embedder=emb, dense=True, sparse=search == "hybrid", rerank=rr)
                retrieval_rows(
                    run,
                    settings,
                    registry,
                    f"{emb.split('/')[-1]}|{search}|{'rerank' if rr else '-'}",
                    cfg,
                    items,
                )
    for rr in (False, True):  # sparse-only does not depend on the embedder
        cfg = replace(base, dense=False, sparse=True, rerank=rr)
        retrieval_rows(
            run, settings, registry, f"bm25|sparse|{'rerank' if rr else '-'}", cfg, items
        )
    return run.finish("AR-2 · Embedding × arama × reranker", _notes(items), "recall@5")


def ar3(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    base = _base_cfg(settings)
    dated = [i for i in items if i.get("referans_tarihi") and i.get("kaynak_maddeler")]
    run = Run(
        settings,
        "ar3_temporal",
        {"deney": "AR-3", "n": len(dated), "veri": data_fingerprint(dated)},
    )
    for on in (False, True):
        variant = f"tarih filtresi {'açık' if on else 'kapalı'}"
        if run.has_row(variant):
            continue
        cfg = replace(base, date_filter=on)
        retr = build_retriever(settings, cfg, registry)
        for name, sub in subsets(dated).items():
            res = evaluate_retrieval(retr, sub, use_ref_date=True)
            warned = 0
            for it in sub:
                rr = retr.retrieve(
                    it["soru"], {"ref_date": date.fromisoformat(it["referans_tarihi"])}
                )
                gold = {a.split("~")[0] for a in it["kaynak_maddeler"]}
                warned += int(
                    any(
                        "referans_tarihinden_sonra_degismis" in a.warnings
                        for a in rr.articles
                        if a.article.id in gold
                    )
                )
            sm = res["summary"]
            run.add({"varyant": variant, "alt_kume": name, "n": sm["n"],
                     "recall@5": sm["recall@5"], "mrr": sm["mrr"],
                     "degisiklik_uyarisi_orani": warned / len(sub) if sub else None})  # fmt: skip
    notes = _notes(dated) + (
        "\n\n`degisiklik_uyarisi_orani`: altın maddenin, referans tarihinden sonra değiştiği için "
        "uyarıyla işaretlendiği soruların oranı. Bu alt kümedeki tüm maddeler referans tarihinden sonra "
        "değiştiğinden ideal değer 1,0'dır. Eski madde metinleri sistemde olmadığından (D-009) tarih "
        "filtresi getirme sırasını değil, uyarıları ve mülga madde elemeyi etkiler."
    )
    return run.finish("AR-3 · Tarihe duyarlı getirme", notes, "degisiklik_uyarisi_orani")


def parse_conflict(raw: str) -> bool | None:
    """The model sometimes writes the key with Turkish letters ("çelişki"); accept both."""
    m = re.search(r'"[cç]eli[sş]ki"\s*:\s*(true|false)', raw, re.IGNORECASE)
    return m.group(1).lower() == "true" if m else None


def ar4(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    """Conflict classification on candidate (lower, upper) norm pairs with the local LLM.
    Precision/recall need human labels in eval/datasets/ar4_conflict_pairs.jsonl ('etiket')."""
    from mevzuatai.core.interfaces import ChatMessage
    from mevzuatai.generation.llm import build_llm

    llm = build_llm(settings, num_ctx=AR4_NUM_CTX)
    pairs_path = settings.eval_dir / "datasets" / "ar4_conflict_pairs.jsonl"
    pairs = load_jsonl(pairs_path) if pairs_path.exists() else []
    if not pairs:  # first run: write the candidate pairs for the team to label ("etiket")
        pairs = [
            {"id": it["id"], "ust": it["kaynak_maddeler"][0], "alt": it["kaynak_maddeler"][1], "etiket": None}
            for it in items if it.get("tip") == "celiskili" and len(it.get("kaynak_maddeler", [])) == 2
        ][:60]  # fmt: skip
        pairs_path.write_text(
            "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pairs), "utf-8"
        )
    source = "insan"
    ai_path = settings.eval_dir / "datasets" / "labels" / "ar4_yapay_zeka.jsonl"
    if all(p.get("etiket") is None for p in pairs) and ai_path.exists():
        ai = {r["id"]: r.get("etiket") for r in load_jsonl(ai_path)}
        pairs, source = [p | {"etiket": ai.get(p["id"])} for p in pairs], "yapay zekâ"
    system = (
        "İki mevzuat maddesini karşılaştır. Aynı konuda birbiriyle bağdaşmayan (birini uygulamak diğerini ihlal "
        'etmeyi gerektiren) hükümler varsa çelişki vardır. Sadece JSON: {"celiski": true/false, "gerekce": "..."}'
    )
    run = Run(
        settings,
        "ar4_conflict",
        {
            "deney": "AR-4",
            "n": len(pairs),
            "llm": llm.name,
            "metin": "tam madde",
            # labels are left out on purpose: they may be added while a run is unfinished
            "ciftler": [[p["id"], p["ust"], p["alt"]] for p in pairs],
        },
    )
    preds = []
    for p in pairs:
        u, a = registry.articles.get(p["ust"]), registry.articles.get(p["alt"])
        if not u or not a:
            continue
        key = f"ar4|{p['ust']}|{p['alt']}"
        if (hit := run.cached(key)) is not None:
            preds.append((hit["tahmin"], p.get("etiket")))  # label read fresh: may be added later
            continue
        txt = f"ÜST NORM ({u[0].short_name}, md. {u[1].display_number}):\n{u[1].text}\n\nALT NORM ({a[0].short_name}, md. {a[1].display_number}):\n{a[1].text}"
        raw = llm.complete(
            [ChatMessage("system", system), ChatMessage("user", txt)],
            max_tokens=200,
            json_mode=True,
        )
        pred = parse_conflict(raw)
        preds.append((pred, p.get("etiket")))
        run.cache(key, {"tahmin": pred})
        run.raw({**p, "tahmin": pred, "ham": raw})
    labelled = [(pr, lb) for pr, lb in preds if lb is not None and pr is not None]
    row: dict[str, Any] = {
        "varyant": llm.name,
        "n_cift": len(preds),
        "tahmin_celiski": sum(1 for pr, _ in preds if pr),
        "n_gecersiz": sum(1 for pr, _ in preds if pr is None),
        "n_etiketli": len(labelled),
    }
    if labelled:
        tp = sum(1 for pr, lb in labelled if pr and lb)
        fp = sum(1 for pr, lb in labelled if pr and not lb)
        fn = sum(1 for pr, lb in labelled if not pr and lb)
        row |= {
            "etiket_kaynagi": source,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": len(labelled) - tp - fp - fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
        }
    run.add(row)
    notes = "Aday çiftler: farklı katmanlardan, atıfla bağlı maddeler. "
    notes += (
        "Etiketli çift yok: precision/recall hesaplanamadı. `ar4_conflict_pairs.jsonl` içindeki `etiket` alanını "
        "ekip doldurduktan sonra deneyi yeniden çalıştırın."
        if not labelled
        else f"{len(labelled)} etiketli çift üzerinde (etiket kaynağı: {source})."
    )
    return run.finish("AR-4 · Çelişki tespiti", notes)


_ONES = ["bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TENS = ["on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_NUMBER_WORDS = re.compile(rf"\b({'|'.join(_TENS)})?\s*({'|'.join(_ONES)})?\b")


def numbers_in(text: str) -> set[int]:
    """Numbers written in digits, plus 1..99 written in words ("on beş", "onbeş")."""
    found = {int(n) for n in re.findall(r"\d+", text)}
    for m in _NUMBER_WORDS.finditer(text.replace("İ", "i").lower()):
        tens, ones = m.groups()
        if tens or ones:
            found.add(
                (10 * (_TENS.index(tens) + 1) if tens else 0)
                + (_ONES.index(ones) + 1 if ones else 0)
            )
    return found


def has_unsupported_number(sentence: str, allowed: str) -> bool:
    """True if a number in digits in the sentence is found neither in digits nor in words in
    `allowed` (cited articles with their document and article numbers, plus the question)."""
    digits = re.findall(r"\d+", re.sub(r"\[[^\]]*\]", "", sentence))
    return not {int(n) for n in digits} <= numbers_in(allowed)


def _answer_metrics(
    svc: Any, registry: ArticleRegistry, it: dict[str, Any], verify: bool, run: Run,
    variant: str, subset: str,
) -> dict[str, float]:  # fmt: skip
    """Answer one question and return its contributions to the generation metrics."""
    t0 = time.time()
    ref = it.get("referans_tarihi")
    a = svc.answer(it["soru"], {"ref_date": date.fromisoformat(ref)} if ref else None)
    m: dict[str, float] = {"sure": time.time() - t0}
    run.raw({"varyant": variant, "alt_kume": subset, "id": it["id"], "soru": it["soru"],
             "gold": it.get("kaynak_maddeler"), **a.to_dict()})  # fmt: skip
    if not it.get("kaynak_maddeler"):
        m["dogru_ret"] = 1.0 if a.not_found else 0.0
        return m
    gold = {g.split("~")[0] for g in it["kaynak_maddeler"]}
    m["cevap"] = 0.0 if a.not_found else 1.0
    if not a.not_found and a.cited:
        m["altin_atif"] = 1.0 if gold & set(a.cited) else 0.0
        m["atif_kesinligi"] = sum(c in gold for c in a.cited) / len(a.cited)
        # Proxy for hallucination: final sentences with numbers absent from the cited article.
        sents = (
            [s for s in a.sentences if s.sources and s.supported is not False]
            if verify
            else [s for s in a.sentences if s.sources]
        )
        src = " ".join(
            registry.articles[aid][1].text for aid in a.cited if aid in registry.articles
        )
        bad = sum(
            int(any(n_ not in src for n_ in re.findall(r"\d+", re.sub(r"\[[^\]]*\]", "", s.text))))
            for s in sents
        )
        m["sayi_uydurma"] = bad / len(sents) if sents else 0.0
        # The raw proxy above also counts law numbers and "15" for "on beş" (D-023).
        cited = [registry.articles[aid] for aid in a.cited if aid in registry.articles]
        allowed = " ".join(
            [it["soru"], src]
            + [f"{d.title} {d.short_name} {d.law_number} {x.display_number}" for d, x in cited]
        )
        net = sum(has_unsupported_number(s.text, allowed) for s in sents)
        m["sayi_uydurma_net"] = net / len(sents) if sents else 0.0
    return m


def generation_rows(
    run: Run, settings: Settings, registry: ArticleRegistry, variant: str, cfg: RetrievalConfig,
    items: list[dict[str, Any]], n: int, verifier: str = "hybrid", verify: bool = True,
) -> None:  # fmt: skip
    from mevzuatai.generation.answer import AnswerService, GenerationConfig
    from mevzuatai.generation.llm import build_llm

    svc: AnswerService | None = None

    def service() -> AnswerService:  # built lazily: a fully cached variant loads no models
        nonlocal svc
        if svc is None:
            _ensure_index(settings, cfg)
            svc = AnswerService(
                build_retriever(settings, cfg, registry),
                build_llm(settings),
                GenerationConfig(verify=verify, verifier=verifier),
            )
        return svc

    for name, sub in subsets(items).items():
        if run.has_row(variant, name):
            continue
        ans = stratified_sample([i for i in sub if i.get("kaynak_maddeler")], n)
        una = stratified_sample([i for i in sub if not i.get("kaynak_maddeler")], max(5, n // 4))
        types = Counter(str(i.get("tip")) for i in ans)
        stats: dict[str, list[float]] = {
            k: []
            for k in (
                "cevap",
                "altin_atif",
                "atif_kesinligi",
                "sayi_uydurma",
                "sayi_uydurma_net",
                "dogru_ret",
                "sure",
            )
        }
        for it in ans + una:
            key = f"uretim|{variant}|{name}|{it['id']}"
            m = run.cached(key)
            if m is None:
                m = _answer_metrics(service(), registry, it, verify, run, variant, name)
                run.cache(key, m)
            for k, v in m.items():
                stats[k].append(v)
        run.add({"varyant": variant, "alt_kume": name, "n_cevaplanabilir": len(ans), "n_cevapsiz": len(una),
                 "tip_dagilimi": ", ".join(f"{t}: {c}" for t, c in sorted(types.items())),
                 **{k: (mean(v) if v else None) for k, v in stats.items()}})  # fmt: skip


def ar5(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    base = _base_cfg(settings)
    run = Run(
        settings,
        "ar5_verification",
        {
            "deney": "AR-5",
            "n_gen": n_gen,
            "base": asdict(base),
            "ornekleme": SAMPLING,
            "veri": data_fingerprint(items),
        },
    )
    for label, verify, verifier in (
        ("doğrulama yok", False, "none"),
        ("kural", True, "rule"),
        ("LLM hakem", True, "llm"),
        ("hibrit", True, "hybrid"),
    ):
        generation_rows(
            run, settings, registry, label, base, items, n_gen, verifier=verifier, verify=verify
        )
    notes = _notes(items) + (
        "\n\nMetrikler: `cevap` = cevaplanabilir sorularda cevap verme oranı; `altin_atif` = cevapların altın "
        "maddeye atıf yapma oranı; `atif_kesinligi` = atıfların altın kümede olma oranı; `sayi_uydurma` = "
        "atıf yapılan maddede geçmeyen bir sayı içeren cümle oranı (uydurma için deterministik vekil ölçü); "
        "`sayi_uydurma_net` = aynı ölçü, soruda ya da kanun/madde numarasında geçen ve yazıyla yazılmış sayılar hariç; "
        "`dogru_ret` = cevapsız sorularda 'bulunamadı' deme oranı; `sure` = soru başına saniye."
    )
    return run.finish("AR-5 · Doğrulama katmanı", notes, "dogru_ret")


def ablation(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    base = _base_cfg(settings)
    steps = [
        ("temel (fixed, dense)", replace(base, strategy="fixed", sparse=False, rerank=False, citation_expansion=False, synonyms=False)),
        ("+madde bölütleme", replace(base, sparse=False, rerank=False, citation_expansion=False, synonyms=False)),
        ("+hibrit", replace(base, rerank=False, citation_expansion=False, synonyms=False)),
        ("+eşanlamlılar", replace(base, rerank=False, citation_expansion=False)),
        ("+reranker", replace(base, citation_expansion=False)),
        ("+atıf genişletme", base),
    ]  # fmt: skip
    run = Run(
        settings,
        "ablation",
        {
            "deney": "Ablation",
            "adimlar": [s for s, _ in steps],
            "n_gen": n_gen,
            "ornekleme": SAMPLING,
            "veri": data_fingerprint(items),
        },
    )
    for label, cfg in steps:
        retrieval_rows(run, settings, registry, label, cfg, items)
    if n_gen:
        generation_rows(
            run,
            settings,
            registry,
            "+atıf genişletme (doğrulamasız üretim)",
            base,
            items,
            n_gen,
            verify=False,
            verifier="none",
        )
        generation_rows(run, settings, registry, "+doğrulama (hibrit)", base, items, n_gen)
    return run.finish(
        "Ablation · temel → +madde → +hibrit → +eşanlamlı → +reranker → +atıf → +doğrulama",
        _notes(items),
        "recall@5",
    )


# Questions seen while choosing the "not found" threshold; everything else is held out.
DEV_RUNS = ("2026-12-24_ar5_verification", "2026-12-26_ar5_verification")
OLD_THRESHOLD = 0.02


def _seen_ids(settings: Settings) -> set[str]:
    import gzip

    seen: set[str] = set()
    for name in DEV_RUNS:
        path = settings.eval_dir / "results" / name / "raw.jsonl.gz"
        if not path.exists():
            raise FileNotFoundError(f"geliştirme soruları okunamadı: {path}")
        with gzip.open(path, "rt", encoding="utf-8") as f:
            seen |= {json.loads(line)["id"] for line in f}
    return seen


def refusal(
    settings: Settings, items: list[dict[str, Any]], registry: ArticleRegistry, n_gen: int
) -> Path:
    """Does the reranker threshold refuse unanswerable questions without losing answerable ones?

    Answerable questions only need retrieval (are they wrongly refused?). Unanswerable ones that
    pass the old threshold are answered in full, because the model itself may still refuse."""
    from mevzuatai.generation.answer import AnswerService, GenerationConfig, best_rerank_score
    from mevzuatai.generation.llm import build_llm

    cfg = _base_cfg(settings)
    new = GenerationConfig().min_rerank_score
    seen = _seen_ids(settings)
    # With university documents loaded this is a different measurement: keep the original result.
    local = sorted({d.institution for d, _ in registry.articles.values() if d.layer >= 3})
    config: dict[str, Any] = {
        "deney": "Ret eşiği", "eski": OLD_THRESHOLD, "yeni": new, "veri": data_fingerprint(items),
        "belge": len(registry.documents), "universite": local,
    }  # fmt: skip
    run = Run(settings, "ret_esigi_universiteli" if local else "ret_esigi", config)
    _ensure_index(settings, cfg)
    retr = build_retriever(settings, cfg, registry)
    svc = AnswerService(retr, build_llm(settings), GenerationConfig(min_rerank_score=OLD_THRESHOLD))
    groups: dict[tuple[str, bool], list[dict[str, Any]]] = {}
    for n, it in enumerate(items, 1):
        rec = run.cached(it["id"])
        if rec is None:
            ref = it.get("referans_tarihi")
            filters = {"ref_date": date.fromisoformat(ref)} if ref else None
            res = retr.retrieve(it["soru"], filters)
            gold = it.get("kaynak_maddeler") or []
            rec = {
                "puan": best_rerank_score(res),
                "recall@5": recall_at_k([a.article.id for a in res.articles], gold, 5)
                if gold
                else None,
                "bulunamadi": None,
                "cevap": None,
            }
            if not it.get("kaynak_maddeler"):
                a = svc.answer(it["soru"], filters, retrieval=res)
                rec |= {"bulunamadi": a.not_found, "cevap": a.answer}
            run.raw({"id": it["id"], "soru": it["soru"], "ayrilmis": it["id"] not in seen, **rec})
            run.cache(it["id"], rec)
        if n % 25 == 0:
            log.info("%d / %d soru", n, len(items))
        groups.setdefault(
            ("ayrılmış" if it["id"] not in seen else "geliştirme", bool(it.get("kaynak_maddeler"))),
            [],
        ).append(rec)
    for (part, answerable), recs in sorted(groups.items()):
        for threshold in (OLD_THRESHOLD, new):
            refused = [
                x["puan"] < threshold or (not answerable and bool(x["bulunamadi"])) for x in recs
            ]
            run.add(
                {
                    "varyant": f"eşik {threshold}",
                    "alt_kume": part,
                    "soru_turu": "cevaplanabilir" if answerable else "cevapsız",
                    "n": len(recs),
                    "reddedilen": sum(refused),
                    "ret_orani": mean(refused),
                    "recall@5": mean(x["recall@5"] for x in recs) if answerable else None,
                }
            )
    notes = (
        "`ret_orani` cevapsız sorularda yüksek, cevaplanabilir sorularda sıfıra yakın olmalıdır. "
        "Cevaplanabilir sorularda yalnızca eşiğin yol açtığı ret sayılır. **geliştirme** = eşik seçilirken görülen "
        "sorular; **ayrılmış** = eşik seçilirken görülmemiş sorular (asıl sonuç)."
    )
    return run.finish("Ret eşiği · mevzuatta karşılığı olmayan sorular", notes)


def _notes(items: list[dict[str, Any]]) -> str:
    sub = {k: len(v) for k, v in subsets(items).items()}
    return (
        f"Veri: {sub}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular "
        "(gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; "
        "**yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); "
        "**dogrulanmis** = iki etiketleyicinin onayladığı sorular."
    )


def run_experiment(
    settings: Settings, name: str, n_gen: int = 40, max_items: int | None = None
) -> list[Path]:
    items = load_eval_items(settings, max_items)
    from mevzuatai.parse.pipeline import load_parsed

    registry = ArticleRegistry(load_parsed(settings))
    fns = {
        "ar1": ar1,
        "ar2": ar2,
        "ar3": ar3,
        "ar4": ar4,
        "ar5": ar5,
        "ablation": ablation,
        "ret": refusal,
    }
    names = list(EXPERIMENTS) if name == "all" else [name]
    return [fns[n](settings, items, registry, n_gen) for n in names]
