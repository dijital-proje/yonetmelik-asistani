"""AR-7: is the confidence shown with an answer calibrated, and does recalibration help?

An answer counts as *correct* when it cites at least one gold article; an answer given to an
unanswerable question counts as wrong. This is a proxy (a gold citation does not prove the
text is complete, see rapor §5.6), but it is the one the earlier experiments used.

Protocol (D-034): the maps (Platt scaling, isotonic regression) are fitted on the answers the
current configuration gave in AR-5 ("hibrit", 2026-12-26) and evaluated on the answers it gave
to the held-out AR-6 test questions, which were never used to choose anything.
"""

from __future__ import annotations

import gzip
import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mevzuatai.core.config import Settings
from mevzuatai.eval.experiments import Run
from mevzuatai.eval.stats import (
    brier,
    ece,
    fit_isotonic,
    fit_platt,
    isotonic,
    platt,
    reliability_bins,
)

DEV_RUN = "2026-12-26_ar5_verification"
DEV_VARIANT = "hibrit"


def _read(path: Path) -> list[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _correct(gold: list[str], cited: list[str]) -> bool:
    return bool(gold) and any(c in gold for c in cited)


def dev_points(settings: Settings) -> list[tuple[float, bool]]:
    path = settings.eval_dir / "results" / DEV_RUN / "raw.jsonl.gz"
    pts = []
    for r in _read(path):
        if r.get("varyant") != DEV_VARIANT or r.get("not_found"):
            continue
        pts.append((float(r["confidence"]), _correct(r.get("gold") or [], r.get("cited") or [])))
    return pts


def latest_ar6(settings: Settings) -> Path:
    runs = sorted((settings.eval_dir / "results").glob("*_ar6_cevaplanabilirlik"))
    for d in reversed(runs):
        for name in ("raw.jsonl.gz", "raw.jsonl"):
            if (d / name).exists():
                return d / name
    raise FileNotFoundError("AR-6 test çalıştırması bulunamadı: önce `mevzuatai eval-cevaplanabilirlik`")


def test_points(path: Path, threshold: float) -> list[tuple[float, bool]]:
    """Answers the current system (threshold only, no judge) gave on the AR-6 test questions."""
    pts = []
    for r in _read(path):
        if r["puan"] < threshold or r.get("bulunamadi") or r.get("guven") is None:
            continue
        pts.append((float(r["guven"]), _correct(r.get("altin") or [], r.get("atiflar") or [])))
    return pts


def _bootstrap_ece(pts: list[tuple[float, bool]], n_boot: int = 2000) -> tuple[float, float]:
    rng = random.Random(7)
    vals = []
    for _ in range(n_boot):
        s = [pts[rng.randrange(len(pts))] for _ in pts]
        vals.append(ece([c for c, _ in s], [y for _, y in s]))
    vals.sort()
    return vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]


def _plot(run: Run, curves: dict[str, list[tuple[float, bool]]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], ls="--", color="#9ca3af", lw=1, label="mükemmel kalibrasyon")
    for (name, pts), color in zip(curves.items(), ("#dc2626", "#2563eb", "#059669"), strict=False):
        bins = reliability_bins([c for c, _ in pts], [y for _, y in pts], 5)
        ax.plot([b["guven"] for b in bins], [b["dogruluk"] for b in bins], marker="o", color=color,
                label=name)  # fmt: skip
    ax.set_xlabel("gösterilen güven")
    ax.set_ylabel("doğru cevap oranı (altın maddeye atıf)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(run.dir / "guvenilirlik_diyagrami.png", dpi=150)
    plt.close(fig)


def ar7(settings: Settings) -> Path:
    from mevzuatai.generation.answer import GenerationConfig

    dev = dev_points(settings)
    test_path = latest_ar6(settings)
    test = test_points(test_path, GenerationConfig().min_rerank_score)
    a, b = fit_platt([c for c, _ in dev], [y for _, y in dev])
    steps = fit_isotonic([c for c, _ in dev], [y for _, y in dev])
    maps: dict[str, Callable[[float], float]] = {
        "ham güven": lambda c: c,
        "Platt": lambda c: platt(a, b, c),
        "izotonik": lambda c: isotonic(steps, c),
    }
    run = Run(settings, "ar7_kalibrasyon", {"deney": "AR-7 kalibrasyon", "gelistirme": f"{DEV_RUN}/{DEV_VARIANT}",
              "test": str(test_path.parent.name), "platt": [round(a, 4), round(b, 4)]})  # fmt: skip
    curves = {}
    for split, pts in (("geliştirme", dev), ("test", test)):
        for name, f in maps.items():
            mapped = [(f(c), y) for c, y in pts]
            lo, hi = _bootstrap_ece(mapped) if mapped else (float("nan"), float("nan"))
            run.add({"bolum": split, "harita": name, "n": len(mapped),
                     "dogru_orani": sum(y for _, y in mapped) / len(mapped) if mapped else None,
                     "ort_guven": sum(c for c, _ in mapped) / len(mapped) if mapped else None,
                     "ECE": ece([c for c, _ in mapped], [y for _, y in mapped]),
                     "ECE_%95_GA": f"[{lo:.3f}; {hi:.3f}]",
                     "Brier": brier([c for c, _ in mapped], [y for _, y in mapped])})  # fmt: skip
            if split == "test":
                curves[name] = mapped
    for b_ in reliability_bins([c for c, _ in test], [y for _, y in test], 5):
        run.add({"bolum": "test · ham güven dilimleri", "harita": f"{b_['alt']:.1f}–{b_['ust']:.1f}",
                 "n": int(b_["n"]), "dogru_orani": b_["dogruluk"], "ort_guven": b_["guven"]})  # fmt: skip
    if test:
        _plot(run, curves)
    (run.dir / "harita.json").write_text(
        json.dumps({"platt": {"a": a, "b": b}, "izotonik": steps}, indent=1), "utf-8"
    )
    notes = (
        "Doğru = cevap en az bir altın maddeye atıf yapıyor; cevapsız soruya verilen cevap yanlıştır (vekil ölçü). "
        "Haritalar geliştirme bölümünde (AR-5 hibrit cevapları) öğrenildi, test bölümünde (AR-6 ayrılmış sorularına "
        "verilen cevaplar) değerlendirildi. ECE: 10 eşit genişlikte dilim; güven aralığı soru düzeyinde bootstrap "
        "(2000). Küçük örneklemde ECE gürültülüdür; Brier skoru da verildi (düşük daha iyi)."
    )
    return run.finish("AR-7 · Güven skoru kalibrasyonu", notes)
