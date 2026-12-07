"""M8: regression evaluation triggered by document/version changes.

The manifest's per-document sha256 values form a fingerprint. When it differs from the one stored
in the last regression state, the smoke sets (and the retrieval part of the QA dataset) are
re-evaluated and compared with the previous run. A metric drop larger than the tolerance is
reported as a regression.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

# Metrics where higher is better; only these are compared between runs.
TRACKED = (
    "duman_getirme.hit@5",
    "duman_getirme.mrr",
    "veri_seti_getirme.hit@5",
    "veri_seti_getirme.mrr",
    "duman_cevap.kaynakli_oran",
    "duman_cevap.altin_atif_oran",
    "duman_cevap.bulunamadi_oran",
)


def manifest_docs(manifest_path: Path) -> dict[str, str]:
    """doc id -> sha256 for successfully downloaded documents."""
    docs: dict[str, str] = {}
    if not manifest_path.exists():
        return docs
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if e.get("status") == "ok" and e.get("sha256"):
            docs[e["id"]] = e["sha256"]
    return docs


def fingerprint(docs: dict[str, str]) -> str:
    payload = "\n".join(f"{k}:{docs[k]}" for k in sorted(docs))
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class DocChanges:
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)

    @property
    def any(self) -> bool:
        return bool(self.added or self.removed or self.modified)

    def to_dict(self) -> dict[str, list[str]]:
        return {"eklenen": self.added, "kaldirilan": self.removed, "degisen": self.modified}


def diff_docs(old: dict[str, str], new: dict[str, str]) -> DocChanges:
    return DocChanges(
        added=sorted(set(new) - set(old)),
        removed=sorted(set(old) - set(new)),
        modified=sorted(k for k in set(old) & set(new) if old[k] != new[k]),
    )


def flatten(summary: dict[str, Any], prefix: str = "") -> dict[str, float]:
    out: dict[str, float] = {}
    for k, v in summary.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, f"{key}."))
        elif isinstance(v, int | float) and not isinstance(v, bool):
            out[key] = float(v)
    return out


def compare(
    old: dict[str, Any] | None, new: dict[str, Any], tolerance: float = 0.02
) -> list[dict[str, Any]]:
    """Rows for every tracked metric present in `new`; `gerileme` marks drops beyond tolerance."""
    o, n = flatten(old or {}), flatten(new)
    rows = []
    for m in TRACKED:
        if m not in n:
            continue
        prev = o.get(m)
        delta = None if prev is None else n[m] - prev
        rows.append({"metrik": m, "onceki": prev, "simdi": n[m], "fark": delta,
                     "gerileme": delta is not None and delta < -tolerance})  # fmt: skip
    return rows


def load_state(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def render_report(
    changes: DocChanges, rows: list[dict[str, Any]], forced: bool, tolerance: float
) -> str:
    def f(x: float | None) -> str:
        return "—" if x is None else f"{x:.3f}"

    lines = [
        f"# Regresyon değerlendirmesi — {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "Tetikleyici: "
        + ("elle (`--force`)" if forced and not changes.any else "manifest değişikliği"),
        "",
        "## Belge değişiklikleri",
        f"- Eklenen: {', '.join(changes.added) or '—'}",
        f"- Kaldırılan: {', '.join(changes.removed) or '—'}",
        f"- Değişen (sha256): {', '.join(changes.modified) or '—'}",
        "",
        f"## Metrikler (gerileme eşiği: {tolerance:.2f})",
        "",
        "| Metrik | Önceki | Şimdi | Fark | Durum |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        status = "⚠️ gerileme" if r["gerileme"] else ("yeni" if r["onceki"] is None else "ok")
        lines.append(
            f"| {r['metrik']} | {f(r['onceki'])} | {f(r['simdi'])} | {f(r['fark'])} | {status} |"
        )
    lines += [
        "",
        "Not: duman setleri geliştirici kontrollüdür; veri seti getirme metriği taslak sorular "
        "içerebilir (iki etiketleyicili doğrulama değildir).",
    ]
    return "\n".join(lines) + "\n"


@dataclass
class RegressionResult:
    ran: bool
    changes: DocChanges
    rows: list[dict[str, Any]]
    out_dir: Path | None

    @property
    def regressed(self) -> bool:
        return any(r["gerileme"] for r in self.rows)


def run_regression(
    manifest_path: Path,
    state_path: Path,
    results_root: Path,
    evaluate: Callable[[], dict[str, Any]],
    rebuild: Callable[[], None] | None = None,
    force: bool = False,
    tolerance: float = 0.02,
) -> RegressionResult:
    """Evaluate only when the manifest changed (or `force`); persist the new baseline."""
    docs = manifest_docs(manifest_path)
    state = load_state(state_path)
    changes = diff_docs(state["docs"] if state else {}, docs)
    if state and not changes.any and not force:
        return RegressionResult(False, changes, [], None)

    # First run only records a baseline: the current index already reflects the manifest.
    if rebuild and state and changes.any:
        rebuild()
    summary = evaluate()
    rows = compare(state["summary"] if state else None, summary, tolerance)

    out = results_root / f"{datetime.now():%Y-%m-%d}_regression"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(
        json.dumps({"degisiklikler": changes.to_dict(), "ozet": summary, "karsilastirma": rows},
                   ensure_ascii=False, indent=1), encoding="utf-8")  # fmt: skip
    (out / "report.md").write_text(render_report(changes, rows, force, tolerance), "utf-8")

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"fingerprint": fingerprint(docs), "docs": docs, "summary": summary,
                    "run_at": datetime.now().isoformat(timespec="seconds"),
                    "result_dir": out.name}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )  # fmt: skip
    return RegressionResult(True, changes, rows, out)
