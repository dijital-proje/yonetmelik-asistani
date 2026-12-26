"""Self-contained HTML page for labelling (M9 questions and AR-4 conflict pairs).

Annotators open the file in a browser: no installation, no server. Labels are kept in the browser
and downloaded as the files that `label-agree`, `label-finalize` and `ar4-finalize` read. The page
never shows the model's own AR-4 predictions, so that annotators are not influenced by them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mevzuatai.core.models import ParsedDocument
from mevzuatai.eval.labeling import load_jsonl

TEMPLATE = Path(__file__).with_name("label_page.html")
PLACEHOLDER = "__VERI__"


def build_page(
    draft: Path, pairs: Path, docs: list[ParsedDocument], out: Path
) -> dict[str, int]:  # fmt: skip
    questions, ar4 = load_jsonl(draft), load_jsonl(pairs)
    needed = {a for q in questions for a in q.get("kaynak_maddeler", [])}
    needed |= {p[k] for p in ar4 for k in ("ust", "alt")}
    articles: dict[str, dict[str, Any]] = {
        a.id: {
            "belge": d.document.title,
            "no": a.display_number,
            "baslik": a.title,
            "metin": a.text,
            "yururluk": a.valid_from.isoformat() if a.valid_from else None,
            "url": d.document.source_url,
        }
        for d in docs
        for a in d.articles
        if a.id in needed
    }
    data = {
        "sorular": questions,
        "ciftler": [{k: p[k] for k in ("id", "ust", "alt")} for p in ar4],
        "maddeler": articles,
    }
    # "<" is escaped so that no text can close the script element.
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.read_text("utf-8").replace(PLACEHOLDER, blob), encoding="utf-8")
    return {
        "soru": len(questions),
        "cift": len(ar4),
        "madde": len(articles),
        "eksik_madde": len(needed - set(articles)),
    }
