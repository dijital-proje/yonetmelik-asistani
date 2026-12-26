"""M9 labelling workflow: two annotators -> agreement (Cohen's kappa) -> adjudication.

Files (eval/datasets/):
  tr_yokmevzuat_qa_draft.jsonl       drafts (dogrulandi=false)
  labels/<annotator>.jsonl           one label per item: {"id", "karar", "tip", "zorluk", "not"}
                                     karar: kabul | duzelt | ret
  labels/adjudication.jsonl          resolutions for disagreements: {"id", "karar", ...}
  labels/ar4_<annotator>.jsonl       AR-4 conflict labels: {"id", "etiket": true|false|null, "not"}
  labels/ar4_adjudication.jsonl      resolutions for AR-4 disagreements
  labels/yapay_zeka.jsonl            labels by an AI annotator (never counted as a human label)
  tr_yokmevzuat_qa_yz.jsonl          set checked by the AI annotator only; dogrulandi stays false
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
CORRECTABLE = ("soru", "beklenen_cevap", "kaynak_maddeler", "referans_tarihi")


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


def same_label(x: dict[str, Any], y: dict[str, Any]) -> bool:
    """Same decision, same question type and, for 'duzelt', the same corrections. Two different
    corrections are a disagreement: neither may silently win."""
    if x["karar"] != y["karar"]:
        return False
    if x["karar"] == "ret":
        return True
    if (x.get("tip") or "") != (y.get("tip") or ""):
        return False
    return x["karar"] != "duzelt" or all(
        (x.get(k) or None) == (y.get(k) or None) for k in CORRECTABLE
    )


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
        if not same_label(la[i], lb[i])
    ]
    return {
        "n": len(common),
        "kappa_karar": round(cohens_kappa(da, db), 3),
        "kappa_tip": round(cohens_kappa(ta, tb), 3) if all(ta) and all(tb) else None,
        "uyum_orani": round(sum(x == y for x, y in zip(da, db, strict=True)) / len(common), 3),
        "uyusmazlik": disagreements,
    }


def _apply_label(item: dict[str, Any], label: dict[str, Any]) -> dict[str, Any]:
    fields = (*CORRECTABLE, "tip", "zorluk")
    return item | {k: label[k] for k in fields if label.get(k) not in (None, "")}


def finalize_ai(draft: Path, labels: Path, out: Path) -> dict[str, int]:
    """Dataset checked by an AI annotator only (used while there are no human labels).

    Items keep dogrulandi=false: that flag means two human annotators. They carry
    etiketleyen="yapay_zeka" instead, and the experiments report them as their own subset."""
    by_id = labels_by_id(labels)
    stats: Counter[str] = Counter()
    rows = []
    for item in load_jsonl(draft):
        label = by_id.get(item["id"])
        stats[label["karar"] if label else "etiketsiz"] += 1
        if label is None or label["karar"] == "ret":
            continue
        rows.append(_apply_label(item, label) | {"dogrulandi": False, "etiketleyen": "yapay_zeka"})
    out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    return dict(stats)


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
        if final is None and i in la and i in lb and same_label(la[i], lb[i]):
            final = la[i]
        item = dict(item)
        if final is None:
            stats["etiketsiz_veya_cozulmemis"] += 1
            item["dogrulandi"] = False
        elif final["karar"] == "ret":
            stats["ret"] += 1
            continue
        else:
            item = _apply_label(item, final)
            item["dogrulandi"] = True
            item["notlar"] = (item.get("notlar") or "") + f"; etiketleyiciler: {a}, {b}"
            stats["dogrulandi"] += 1
        rows.append(item)
    out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    return dict(stats)


def ar4_finalize(pairs_path: Path, dir_: Path, a: str, b: str) -> dict[str, Any]:
    """Write 'etiket' into the AR-4 pairs where both annotators agree or the pair is adjudicated;
    every other pair stays null and is left out of precision/recall."""
    la, lb = labels_by_id(dir_ / f"ar4_{a}.jsonl"), labels_by_id(dir_ / f"ar4_{b}.jsonl")
    adj = labels_by_id(dir_ / "ar4_adjudication.jsonl")
    pairs = load_jsonl(pairs_path)
    common = [p["id"] for p in pairs if p["id"] in la and p["id"] in lb]
    if not common and not adj:
        return {"n": 0}  # nothing to write: do not wipe existing labels
    unresolved = []
    for p in pairs:
        i = p["id"]
        ea, eb = la.get(i, {}).get("etiket"), lb.get(i, {}).get("etiket")
        p["etiket"] = adj[i].get("etiket") if i in adj else (ea if ea == eb else None)
        if p["etiket"] is None:
            unresolved.append(i)
    pairs_path.write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pairs), encoding="utf-8"
    )
    out: dict[str, Any] = {"n": len(common)}
    if common:
        sa, sb = ([str(x[i].get("etiket")) for i in common] for x in (la, lb))
        out["kappa"] = round(cohens_kappa(sa, sb), 3)
        out["uyum_orani"] = round(sum(x == y for x, y in zip(sa, sb, strict=True)) / len(sa), 3)
    return out | {
        "celiski": sum(p["etiket"] is True for p in pairs),
        "celiski_yok": sum(p["etiket"] is False for p in pairs),
        "cozulmemis": unresolved,
    }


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
                echo(f"--- {aid}\n{article_text(aid)}")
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
