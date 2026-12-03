"""Admin-corrected answers become candidate evaluation items (M8)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from mevzuatai.core.config import Settings


def candidates_path(settings: Settings) -> Path:
    return settings.eval_dir / "datasets" / "feedback_candidates.jsonl"


def append_candidate(
    settings: Settings, question: str, answer: str, sources: list[str], feedback_id: int
) -> Path:
    """Append in TR-YOKMevzuat-QA format. Candidates are NOT verified dataset items until the
    two-annotator labelling step (M9) marks them `dogrulandi: true`."""
    path = candidates_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    item = {
        "id": f"fb-{feedback_id}",
        "soru": question,
        "beklenen_cevap": answer,
        "kaynak_maddeler": sources,
        "zorluk": None,
        "tip": "cevapsiz" if not sources else ("tek_madde" if len(sources) == 1 else "cok_madde"),
        "referans_tarihi": None,
        "dogrulandi": False,
        "notlar": f"yönetici düzeltmesi, {datetime.now(UTC).date().isoformat()}",
        "kaynak": "geri_bildirim",
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path
