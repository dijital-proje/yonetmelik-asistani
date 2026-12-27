"""M12: does any retrieved article actually answer the question (sufficient context)?

The reranker scores *relevance*: an article about yatay geçiş scores high for "how much is the
yatay geçiş application fee?" although no article states a fee. A relevance threshold cannot
separate the two, so a separate judge decides *answerability* before an answer is written.

`EvidenceJudge` asks the model for a verdict and, when it says "answerable", for the sentence
that answers the question, copied from the source. The copy is checked against the source text
deterministically: a verdict whose evidence cannot be found is not trusted. This keeps the
small local model from talking itself into "yes" (see D-033).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from mevzuatai.core.interfaces import ChatMessage, LLMProvider
from mevzuatai.core.text import fold
from mevzuatai.retrieval.retriever import RetrievedArticle

log = logging.getLogger(__name__)

SYSTEM = """Sana bir öğrenci sorusu ve numaralı mevzuat maddeleri verilecek. Görevin cevap yazmak değil, \
maddelerin soruyu CEVAPLAYIP CEVAPLAMADIĞINA karar vermek.

Kurallar:
- Soru belirli bir bilgi istiyor (tutar, süre, gün sayısı, yer, kişi, şart, izin). Maddelerden biri bu bilginin \
kendisini ya da bu konuda kimin karar vereceğini açıkça söylüyorsa "cevap_var": true.
- Maddeler yalnızca aynı konudan söz ediyor ama sorulan bilgiyi içermiyorsa "cevap_var": false. Konu benzerliği yetmez.
- Kendi bilgini kullanma; yalnızca verilen maddelere bak.
- "cevap_var" true ise, soruyu cevaplayan cümleyi maddeden KELİMESİ KELİMESİNE kopyala ("kanit") ve madde numarasını yaz ("kaynak").

Yalnızca JSON döndür: {"cevap_var": true, "kaynak": 2, "kanit": "..."} ya da {"cevap_var": false}"""

TEMPLATE = """MADDELER:
{sources}

SORU: {question}"""


@dataclass
class Verdict:
    answerable: bool
    claimed: bool  # what the model said, before the evidence check
    source: int | None = None
    evidence: str | None = None
    evidence_found: bool | None = None
    raw: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "answerable": self.answerable,
            "claimed": self.claimed,
            "source": self.source,
            "evidence": self.evidence,
            "evidence_found": self.evidence_found,
        }


class AnswerabilityJudge(Protocol):
    name: str

    def judge(self, question: str, sources: Sequence[RetrievedArticle]) -> Verdict: ...


def _source_text(r: RetrievedArticle, max_chars: int) -> str:
    text = " ".join((r.passage or r.article.text).split())
    return text[:max_chars]


def _words(s: str) -> list[str]:
    return re.findall(r"\w+", fold(s))


def evidence_in(
    evidence: str, source: str, min_in_order: float = 0.85, min_run: float = 0.5
) -> bool:
    """Is the quoted evidence really in the source? Exact (folded) containment, or: most of its
    words occur in the source in the same order, and at least half of them as one unbroken run
    (small copy slips such as a dropped "ve" are allowed; scattered common words are not)."""
    ev, src = _words(evidence), _words(source)
    if len(ev) < 3:
        return False
    if " ".join(ev) in " ".join(src):
        return True
    run = 0  # longest common contiguous word run
    prev_run = [0] * (len(src) + 1)
    prev_lcs = [0] * (len(src) + 1)  # longest common subsequence (words in order)
    for w in ev:
        cur_run = [0] * (len(src) + 1)
        cur_lcs = [0] * (len(src) + 1)
        for j, s in enumerate(src, 1):
            if w == s:
                cur_run[j] = prev_run[j - 1] + 1
                run = max(run, cur_run[j])
                cur_lcs[j] = prev_lcs[j - 1] + 1
            else:
                cur_lcs[j] = max(prev_lcs[j], cur_lcs[j - 1])
        prev_run, prev_lcs = cur_run, cur_lcs
    return prev_lcs[-1] / len(ev) >= min_in_order and run / len(ev) >= min_run


def parse_verdict(raw: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


class EvidenceJudge:
    """LLM verdict; with `require_evidence` a "yes" counts only if its quoted evidence is found."""

    def __init__(
        self,
        llm: LLMProvider,
        *,
        require_evidence: bool = True,
        max_sources: int = 4,
        max_chars: int = 1500,
    ) -> None:
        self.llm = llm
        self.require_evidence = require_evidence
        self.max_sources = max_sources
        self.max_chars = max_chars
        self.name = "llm+kanıt" if require_evidence else "llm"

    def judge(self, question: str, sources: Sequence[RetrievedArticle]) -> Verdict:
        chosen = list(sources)[: self.max_sources]
        if not chosen:
            return Verdict(answerable=False, claimed=False)
        listing = "\n\n".join(
            f"{n}. [{r.document.short_name or r.document.title}, md. {r.article.display_number}"
            + (f" – {r.article.title}" if r.article.title else "")
            + f"] {_source_text(r, self.max_chars)}"
            for n, r in enumerate(chosen, 1)
        )
        try:
            raw = self.llm.complete(
                [
                    ChatMessage("system", SYSTEM),
                    ChatMessage("user", TEMPLATE.format(sources=listing, question=question)),
                ],
                temperature=0.0,
                max_tokens=300,
                json_mode=True,
            )
        except Exception as e:  # the judge is a filter: if it fails, do not block the answer
            log.warning("Cevaplanabilirlik denetimi başarısız: %s", e)
            return Verdict(answerable=True, claimed=True, raw=f"hata: {e}")
        data = parse_verdict(raw)
        claimed = bool(data.get("cevap_var"))
        if not claimed:
            return Verdict(answerable=False, claimed=False, raw=raw)
        evidence = str(data.get("kanit") or "").strip() or None
        try:
            k = int(data.get("kaynak") or 0)
        except (TypeError, ValueError):
            k = 0
        source = k if 1 <= k <= len(chosen) else None
        texts = [_source_text(chosen[source - 1], self.max_chars)] if source else []
        # A wrong source number is a small slip; the evidence may still be in another source.
        texts += [_source_text(r, self.max_chars) for r in chosen]
        found = bool(evidence) and any(evidence_in(evidence or "", t) for t in texts)
        answerable = found if self.require_evidence else True
        return Verdict(answerable, True, source, evidence, found, raw)


def build_judge(llm: LLMProvider, mode: str) -> AnswerabilityJudge | None:
    if mode in ("", "none", None):
        return None
    if mode == "llm":
        return EvidenceJudge(llm, require_evidence=False)
    if mode == "llm_evidence":
        return EvidenceJudge(llm, require_evidence=True)
    raise ValueError(f"bilinmeyen cevaplanabilirlik denetimi: {mode}")
