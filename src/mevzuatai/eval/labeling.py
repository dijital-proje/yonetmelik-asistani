"""M9 labelling workflow: two annotators -> agreement (Cohen's kappa) -> adjudication.

Files (eval/datasets/):
  tr_yokmevzuat_qa_draft.jsonl       drafts (dogrulandi=false)
  labels/<annotator>.jsonl           one label per item: {"id", "karar", "tip", "zorluk", "not"}
                                     karar: kabul | duzelt | ret
  labels/adjudication.jsonl          resolutions for disagreements: {"id", "karar", ...}
  tr_yokmevzuat_qa.jsonl             final set; dogrulandi=true only for items both annotators
                                     accepted (or adjudicated as kabul)
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

DECISIONS = ("kabul", "duzelt", "ret")


def cohens_kappa(a: Sequence[str], b: Sequence[str]) -> float:
    """Cohen's kappa for two raters over the same items (nominal labels)."""
    if len(a) != len(b) or not a:
        raise ValueError("eşit uzunlukta, boş olmayan etiket listeleri gerekli")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1.0:
        return 1.0
    return (po - pe) / (1 - pe)


def load_jsonl(p: Path) -> list[dict[str, Any]]:
    return (
        [json.loads(x) for x in p.read_text("utf-8").splitlines() if x.strip()]
        if p.exists()
        else []
    )


def labels_by_id(p: Path) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in load_jsonl(p)}


def agreement(dir_: Path, a: str, b: str) -> dict[str, Any]:
    la, lb = labels_by_id(dir_ / f"{a}.jsonl"), labels_by_id(dir_ / f"{b}.jsonl")
    common = sorted(set(la) & set(lb))
    if not common:
        return {"n": 0}
    da = [la[i]["karar"] for i in common]
    db = [lb[i]["karar"] for i in common]
    ta = [la[i].get("tip", "") for i in common]
    tb = [lb[i].get("tip", "") for i in common]
    disagreements = [
        {"id": i, a: la[i]["karar"], b: lb[i]["karar"]}
        for i in common
        if la[i]["karar"] != lb[i]["karar"]
    ]
    return {
        "n": len(common),
        "kappa_karar": round(cohens_kappa(da, db), 3),
        "kappa_tip": round(cohens_kappa(ta, tb), 3) if all(ta) and all(tb) else None,
        "uyum_orani": round(sum(x == y for x, y in zip(da, db, strict=True)) / len(common), 3),
        "uyusmazlik": disagreements,
    }


def finalize(draft: Path, dir_: Path, a: str, b: str, out: Path) -> dict[str, int]:
    """Write the final dataset. Items are verified only with a 'kabul' agreement or adjudication;
    'duzelt' labels apply the annotator's corrected fields (from the adjudication if present)."""
    la, lb = labels_by_id(dir_ / f"{a}.jsonl"), labels_by_id(dir_ / f"{b}.jsonl")
    adj = labels_by_id(dir_ / "adjudication.jsonl")
    stats: Counter[str] = Counter()
    rows = []
    for item in load_jsonl(draft):
        i = item["id"]
        final = adj.get(i)
        if final is None and i in la and i in lb and la[i]["karar"] == lb[i]["karar"]:
            final = la[i]
        item = dict(item)
        if final is None:
            stats["etiketsiz_veya_cozulmemis"] += 1
            item["dogrulandi"] = False
        elif final["karar"] == "ret":
            stats["ret"] += 1
            continue
        else:
            for k in (
                "soru",
                "beklenen_cevap",
                "kaynak_maddeler",
                "tip",
                "zorluk",
                "referans_tarihi",
            ):
                if final.get(k) not in (None, ""):
                    item[k] = final[k]
            item["dogrulandi"] = True
            item["notlar"] = (item.get("notlar") or "") + f"; etiketleyiciler: {a}, {b}"
            stats["dogrulandi"] += 1
        rows.append(item)
    out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    return dict(stats)


def label_interactive(
    draft: Path,
    out: Path,
    article_text: Callable[[str], str],
    ask: Callable[[str], str] = input,
    echo: Callable[[str], None] = print,
    limit: int | None = None,
) -> int:
    """Terminal labelling loop; resumable (already labelled ids are skipped)."""
    done = labels_by_id(out)
    todo = [it for it in load_jsonl(draft) if it["id"] not in done][: limit or None]
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("a", encoding="utf-8") as f:
        for it in todo:
            echo("\n" + "=" * 80)
            echo(
                f"[{it['id']}] tip={it['tip']} zorluk={it.get('zorluk')} ref.tarih={it.get('referans_tarihi')}"
            )
            echo(f"SORU: {it['soru']}")
            echo(f"BEKLENEN CEVAP: {it['beklenen_cevap']}")
            for aid in it.get("kaynak_maddeler", []):
                echo(f"--- {aid}\n{article_text(aid)[:1500]}")
            karar = ""
            while karar not in DECISIONS and karar != "q":
                karar = ask("Karar [k]abul / [d]üzelt / [r]et / [q]çık: ").strip().lower()[:1]
                karar = {"k": "kabul", "d": "duzelt", "r": "ret", "q": "q"}.get(karar, "")
            if karar == "q":
                break
            rec: dict[str, Any] = {"id": it["id"], "karar": karar}
            if karar == "duzelt":
                for field in ("soru", "beklenen_cevap"):
                    v = ask(f"Yeni {field} (boş = aynı): ").strip()
                    if v:
                        rec[field] = v
                srcs = ask("Kaynak maddeler (virgülle, boş = aynı): ").strip()
                if srcs:
                    rec["kaynak_maddeler"] = [s.strip() for s in srcs.split(",") if s.strip()]
            rec["tip"] = ask(f"Tip (boş = {it['tip']}): ").strip() or it["tip"]
            rec["zorluk"] = ask(f"Zorluk (boş = {it.get('zorluk')}): ").strip() or it.get("zorluk")
            rec["not"] = ask("Not (isteğe bağlı): ").strip()
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
    return n
