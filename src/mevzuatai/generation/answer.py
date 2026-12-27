"""M5: grounded answer generation, citation rendering, verification, confidence, conflicts."""

from __future__ import annotations

import json
import logging
import math
import re
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from typing import Any

from mevzuatai.core.interfaces import ChatMessage, LLMProvider
from mevzuatai.core.models import UNIVERSITY_LAYER, Article, DocType
from mevzuatai.core.text import fold
from mevzuatai.generation.prompts import (
    CHOOSE_SYSTEM,
    CHOOSE_TEMPLATE,
    JUDGE_SYSTEM,
    JUDGE_TEMPLATE,
    SYSTEM_PROMPT,
    USER_TEMPLATE,
)
from mevzuatai.retrieval.quotes import QuoteUnit, whole_paragraph
from mevzuatai.retrieval.retriever import RetrievalResult, RetrievedArticle, Retriever

log = logging.getLogger(__name__)

NOT_FOUND = "Mevzuatta bu konuda hüküm bulunamadı."
DISCLAIMER = (
    "Bu yanıt bilgilendirme amaçlıdır, resmî görüş değildir. "
    "Kesin bilgi için öğrenci işleri ile iletişime geçin."
)
# [K1], [K1, f.2], and the variants small models produce: [1, f.2], [K 1], [K1 f.2], [K2, md.18]
TAG_RE = re.compile(
    r"\[\s*K?\s*(\d+)\s*(?:[,;]?\s*(?:f\.?|fıkra)\s*([0-9a-zçğıöşü]+))?[^\]\[]{0,20}\]", re.I
)
# Sentence end: punctuation, then any citation tags that belong to the sentence, then space.
SENT_END = re.compile(r"([.!?…](?:\s*\[[^\]]+\])*)\s+(?=[A-ZÇĞİÖŞÜ0-9(\"“\-•])")
FOREIGN_RE = re.compile(r"[\u0400-\u04ff\u0600-\u06ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
LEVEL_TR = {"onlisans": "önlisans", "lisans": "lisans", "lisansustu": "lisansüstü"}
TYPE_TR = {
    "kanun": "Kanun",
    "cb_karari": "Cumhurbaşkanı Kararı",
    "yonetmelik": "Yönetmelik",
    "usul_esas": "Usul ve Esaslar",
    "yonerge": "Yönerge",
    "sss": "SSS",
    "duyuru": "Duyuru",
}


SURE_RULE = 0.9  # reranker score that needs no agreement from the model
Quote = tuple[RetrievedArticle, float, QuoteUnit]


def _has_amount(text: str) -> bool:
    """The grading scale ("100 puan üzerinden") is not an answer to "kaç"."""
    return bool(AMOUNT_RE.search(re.sub(r"\b100(?: puan)? üzerinden", " ", text)))


WHEN_Q_RE = re.compile(r"\b(ne zaman|sure\w*|kac (?:gun|hafta|ay)|son gun|gec kal\w*)\b")
_NUMBER_WORDS = dict(
    zip(
        ["bir", "iki", "uc", "dort", "bes", "alti", "yedi", "sekiz", "dokuz", "on"],
        range(1, 11),
        strict=True,
    )
)
_LIMIT_RE = re.compile(
    rf"\b(\d+|{'|'.join(_NUMBER_WORDS)})(?: \(\w+\))? (is gunu|gun|hafta|ay)\b(?=.{{0,40}}\bic(?:inde|erisinde))"
)


def _time_limits(text: str) -> set[tuple[int, str]]:
    """Time limits in a rule: "en geç iki hafta içinde" -> {(2, "hafta")}."""
    return {
        (int(n) if n.isdigit() else _NUMBER_WORDS[n], unit)
        for n, unit in _LIMIT_RE.findall(fold(text))
    }


def _deadline_warning(quotes: list[Quote]) -> list[str]:
    if len({r.document.id for r, _, _ in quotes}) < 2:
        return []
    first, second = (_time_limits(u.text) for _, _, u in quotes[:2])
    if not first or not second or first & second:
        return []
    return [
        "Üniversitenin iki belgesi bu konuda farklı süre veriyor. Hak kaybetmemek için kısa olan "
        "süreye uyun ve öğrenci işlerine sorun."
    ]


def settle_choice(picked: list[int], scores: list[float]) -> list[int]:
    """Combine the model's pick with the reranker's order (rule 1 has the best score).

    The small model is right to pass over rule 1 when the scores are practically tied, and almost
    always wrong when it goes for a clearly weaker rule (D-028). So its pick stands if it has
    rule 1 in it or is about as likely (odds at least half); otherwise rule 1 is taken, provided
    the reranker is sure of it."""

    def odds(s: float) -> float:
        s = min(max(s, 1e-6), 1 - 1e-6)
        return s / (1 - s)

    if picked and (1 in picked or 2 * odds(max(scores[n - 1] for n in picked)) >= odds(scores[0])):
        return sorted(picked)
    return [1] if scores and scores[0] >= SURE_RULE else []


def _best_first(arts: list[RetrievedArticle]) -> list[Quote]:
    rules = [(a, s, u) for a in arts for s, u in a.rules]
    return sorted(rules, key=lambda x: (-x[1], x[0].article.id))


@dataclass
class GenerationConfig:
    verify: bool = True
    verifier: str = "hybrid"  # hybrid (rule, then LLM judge) | llm | rule | none
    # When verification rejects a cited sentence, ask the model once to rewrite the answer
    # (told which sentences were unsupported) and keep the rewrite only if it verifies better.
    repair: bool = True
    # Reranker scores are probabilities (sentence-transformers applies a sigmoid). If the best
    # search hit is below this, retrieval is considered empty -> "not found" without the LLM.
    # 0.02, then 0.2 let weakly related articles through; see D-024 and D-026.
    min_rerank_score: float = 0.4
    # A university rule that matches the question this well is quoted verbatim, without the LLM.
    quote: bool = True
    min_quote_score: float = 0.5
    max_quote_chars: int = 1500  # national paragraphs can be whole pages; those go to the LLM
    rule_candidates: int = 10  # national rules the model chooses from
    min_confidence: float = 0.35
    local_floor: float = 0.5  # the same, when a university rule is the best hit
    relative_floor: float = 0.15  # keep search hits scoring >= 15% of the best one
    max_context_chars: int = 1500
    max_sources: int = 6
    max_tokens: int = 700


@dataclass
class SentenceCheck:
    text: str
    sources: list[int]
    supported: bool | None
    reason: str = ""
    para: str | None = None  # paragraph the rule check found the support in


@dataclass
class Answer:
    question: str
    answer: str
    raw_answer: str
    sources: list[dict[str, Any]]
    cited: list[str]
    confidence: float
    not_found: bool
    warnings: list[str] = field(default_factory=list)
    conflict: str | None = None
    sentences: list[SentenceCheck] = field(default_factory=list)
    disclaimer: str = DISCLAIMER
    llm: str = ""
    timings: dict[str, int] = field(default_factory=dict)
    retrieval_debug: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.answer,
            "raw_answer": self.raw_answer,
            "sources": self.sources,
            "cited": self.cited,
            "confidence": round(self.confidence, 3),
            "not_found": self.not_found,
            "warnings": self.warnings,
            "conflict": self.conflict,
            "sentences": [s.__dict__ for s in self.sentences],
            "disclaimer": self.disclaimer,
            "llm": self.llm,
            "timings": self.timings,
        }


def citation_label(r: RetrievedArticle, para: str | None = None) -> str:
    d, a = r.document, r.article
    label = f"{d.short_name or d.title}, md. {a.display_number}"
    if para:
        label += f"/f. {para}"
    return label


def build_context(sources: list[RetrievedArticle], max_chars: int) -> str:
    blocks = []
    for i, r in enumerate(sources, 1):
        d, a = r.document, r.article
        title = f" – {a.title}" if a.title else ""
        if len(a.text) <= max_chars:
            text = a.text
        elif r.passage:  # long article: the part that matched the question
            text = "… " + r.passage[:max_chars] + " …"
        else:
            text = a.text[:max_chars] + " …"
        blocks.append(
            f"[K{i}] {d.short_name or d.title}, md. {a.display_number}{title} "
            f"(Katman {d.layer}, {TYPE_TR.get(d.doc_type.value, d.doc_type.value)})\n{text}"
        )
    return "\n\n".join(blocks)


def render_citations(text: str, sources: list[RetrievedArticle]) -> tuple[str, list[int]]:
    """Replace [K1, f.2] tags with '[Kısa ad, md. X/f. 2]'. Unknown tags are dropped."""
    used: list[int] = []

    def repl(m: re.Match[str]) -> str:
        k = int(m.group(1))
        if not 1 <= k <= len(sources):
            return ""
        if k not in used:
            used.append(k)
        return f"[{citation_label(sources[k - 1], m.group(2))}]"

    return TAG_RE.sub(repl, text), used


def split_sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    return [p.strip() for p in SENT_END.sub(r"\1\n", text).split("\n") if p.strip()]


_NUM_WORDS = {
    "bir", "iki", "uc", "dort", "bes", "alti", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz",
    "kirk", "elli", "altmis", "yetmis", "seksen", "doksan", "yuz", "bin",
}  # fmt: skip
# Questions whose answer is an amount, and questions that ask for a list ("kimler girebilir").
AMOUNT_Q_RE = re.compile(r"\b(kac|kaci|kaca|kacta|kacini|yuzde|ne kadar)\b")
LIST_Q_RE = re.compile(
    r"\b(kimler\w*|neler\w*|sartlar\w*|kosullar\w*|hangi (?:durum|hal|sart|kosul)\w*)\b"
)
# Not folded: "ön" (as in "ön lisans") must not read as "on".
AMOUNT_RE = re.compile(
    r"\d|\b(?:iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|"
    r"doksan|yüz|yarısı|bir (?:defa|kez|kere|gün|hafta|ay|yıl|yarıyıl|dönem))\b",
    re.I,
)
ADVICE_RE = re.compile(r"(ogrenci islerine|ogrenci isleri ile|danis|ilgili birim)", re.I)
# A sentence opening with a reference back to the previous one ("Bu süre içinde ...") means
# nothing on its own; if that previous sentence was removed, it goes too (on folded text).
ANAPHOR_RE = re.compile(
    r"^(bu|soz konusu|ayni) (sure|durum|nedenle|sekilde|kosul|sart|hak|sinav|tarih|oran|"
    r"miktar|ucret|program|kural|hukum|madde)"
)


DANGLING = "dayandığı cümle çıkarıldı"
# "% 40'tan az, % 60'tan fazla olamaz": a rule with two bounds (on folded text).
_BOUND = r"(\d+(?:[.,]\d+)?)\W{0,3}[td][ae]n"
RANGE_RE = re.compile(rf"{_BOUND} (?:az|dusuk)\b[^.;]{{0,40}}?{_BOUND} (?:fazla|cok|yuksek)\b")
MAX_QUOTE = 400


def quote_half_told_range(s: SentenceCheck, sources: list[RetrievedArticle]) -> bool:
    """Small models tell one bound of a two-sided rule ("limited to 40%"), which misleads and still
    passes a number check. Such a sentence is replaced by the rule's own wording."""
    nums = set(re.findall(r"\d+(?:[.,]\d+)?", TAG_RE.sub(" ", s.text)))
    for k in s.sources:
        for p in sources[k - 1].article.paragraphs or []:
            m = RANGE_RE.search(fold(p.text))
            if m is None or len(p.text) > MAX_QUOTE or len(nums & set(m.groups())) != 1:
                continue
            rule = re.sub(r"^\(\d+\)\s*", "", " ".join(p.text.split())).rstrip(". ")
            para = p.label or str(p.number)
            s.text, s.sources, s.para = f"{rule} [K{k}, f.{para}].", [k], para
            s.supported, s.reason = True, "alıntı"
            return True
    return False


def refers_back(text: str) -> bool:
    """Leans on the previous sentence: "Bu süre ...", "... için de aynı miktar geçerlidir"."""
    t = fold(TAG_RE.sub(" ", text))
    return bool(ANAPHOR_RE.match(t) or re.search(r"\bayni\b", t))


def _cited_paragraphs(kept: list[SentenceCheck], k: int, r: RetrievedArticle) -> str | None:
    """Exact text of the paragraphs the answer rests on, so the reader can check the wording."""
    want = {
        (m.group(2) or "").lower() for s in kept for m in TAG_RE.finditer(s.text) if int(m[1]) == k
    }
    texts = [p.text for p in r.article.paragraphs or [] if {str(p.number), (p.label or "-")} & want]
    return "\n".join(texts) or None


def is_advice(text: str) -> bool:
    return bool(ADVICE_RE.search(fold(TAG_RE.sub(" ", text))))


def retag(text: str, k: int, para: str | None) -> str:
    """Rewrite citation tags pointing at source k to carry `para` (None drops the paragraph)."""

    def repl(m: re.Match[str]) -> str:
        if int(m.group(1)) != k:
            return m.group(0)
        return f"[K{k}, f.{para}]" if para else f"[K{k}]"

    return TAG_RE.sub(repl, text)


def _misused_sources(sentences: list[SentenceCheck]) -> set[int]:
    """Sources cited only by rejected sentences (never by a supported, substantive one)."""
    bad = {k for s in sentences if s.supported is False and s.reason != DANGLING for k in s.sources}
    good = {k for s in sentences if s.supported and not is_advice(s.text) for k in s.sources}
    return bad - good


def _quality(sentences: list[SentenceCheck]) -> tuple[int, int]:
    """(unsupported cited sentences, -supported substantive sentences): lower is better."""
    bad = sum(1 for s in sentences if s.sources and s.supported is False)
    good = sum(1 for s in sentences if s.sources and s.supported and not is_advice(s.text))
    return bad, -good


def rule_supported(sentence: str, source_text: str, min_overlap: float = 0.6) -> bool:
    """Deterministic support check: every number in the sentence (digits or Turkish number
    words) occurs in the source, and most content stems (F5) of the sentence occur there too."""
    from mevzuatai.index.sparse import tokenize

    sent = fold(TAG_RE.sub(" ", sentence))
    src = fold(source_text)
    src_words = set(re.findall(r"[a-z0-9]+", src))
    nums = set(re.findall(r"\d+(?:[.,]\d+)?", sent)) | {
        w for w in re.findall(r"[a-z]+", sent) if w in _NUM_WORDS
    }
    if any(n not in src_words for n in nums):
        return False
    toks = set(tokenize(sent))
    if len(toks) < 3:
        return False
    return len(toks & set(tokenize(src))) / len(toks) >= min_overlap


def without_own_reference(sentence: str, article: Article, para: str | None) -> str:
    """Drop "md. 12, f.1" / "12. maddesine" when it names the cited place itself: these numbers
    are not in the paragraph text. Any other article number stays and must be in the source."""
    n = re.escape(str(article.number))
    f = rf"(?:\s*[,/]?\s*(?:f\.|fıkra)\s*{re.escape(para)}\b)?" if para else ""
    out = re.sub(rf"\b(?:md\.?|madde)\s*{n}\b(?!\s*[-/]\s*\d){f}", " ", sentence, flags=re.I)
    return re.sub(rf"\b{n}\s*(?:\.|['’]?[iıuü]?nc[iıuü])\s*madde\w*", " ", out, flags=re.I)


def _rule_match(s: SentenceCheck, sources: list[RetrievedArticle]) -> tuple[int, str | None] | None:
    """(source no, paragraph label) of the first span that rule-supports the sentence.

    Checks single paragraphs: in a long article, generic words would otherwise always
    "overlap" somewhere. Articles without paragraphs are checked as a whole.
    """
    for k in s.sources:
        art = sources[k - 1].article
        if not art.paragraphs:
            if rule_supported(without_own_reference(s.text, art, None), art.text):
                return k, None
            continue
        for p in art.paragraphs:
            label = p.label or str(p.number)
            if rule_supported(without_own_reference(s.text, art, label), p.text):
                return k, label
    return None


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _parse_json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def best_rerank_score(res: RetrievalResult) -> float:
    return max((a.score for a in res.articles if a.via == "search"), default=0.0)


class AnswerService:
    def __init__(
        self, retriever: Retriever, llm: LLMProvider, config: GenerationConfig | None = None
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.config = config or GenerationConfig()

    # --------------------------------------------------------------- retrieval
    def _retrieve(self, question: str, filters: dict[str, Any] | None) -> RetrievalResult:
        """Search with the student's profile; if that finds nothing, search once more without
        hiding other programme types and newer documents (the answer then says so)."""
        res = self.retriever.retrieve(question, filters)
        f = dict(filters or {})
        if not self._retrieval_empty(res) or not (f.get("student_level") or f.get("ref_date")):
            return res
        f.pop("student_level", None)
        if f.get("ref_date"):
            f["include_newer"] = True
        wider = self.retriever.retrieve(question, f)
        if self._retrieval_empty(wider):
            return res
        wider.debug["widened"] = True
        return wider

    @staticmethod
    def _request(
        filters: dict[str, Any] | None, profile: dict[str, Any] | None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        profile = dict(profile or {})
        filters = dict(filters or {})
        if profile.get("entry_year") and "ref_date" not in filters:
            filters["ref_date"] = date(int(profile["entry_year"]), 9, 1)
        if profile.get("level") and "student_level" not in filters:
            filters["student_level"] = profile["level"]
        return filters, profile

    @staticmethod
    def _prompt_profile(profile: dict[str, Any], res: RetrievalResult) -> dict[str, Any]:
        """The chosen programme type found nothing: do not steer the model with it."""
        if res.debug.get("widened"):
            return {k: v for k, v in profile.items() if k != "level"}
        return profile

    def _select_sources(self, res: RetrievalResult) -> list[RetrievedArticle]:
        """Pick the most relevant articles, then order them by norm hierarchy (brief §1.1).

        Selection is by relevance (weak hits relative to the best one are dropped, citation
        expansions fill at most two slots); ordering by hierarchy puts the governing rule first.
        """
        search = sorted((a for a in res.articles if a.via == "search"), key=lambda a: -a.score)
        if search and res.debug.get("reranked") and search[0].document.layer >= UNIVERSITY_LAYER:
            # The university's own rule answers this: weaker national hits (often expired
            # transitional articles) and their citations only confuse a small model.
            keep = [a for a in search if a.score >= self.config.local_floor * search[0].score]
            return keep[: self.config.max_sources]
        if search and res.debug.get("reranked"):
            top = search[0].score
            search = [
                a
                for i, a in enumerate(search)
                if i < 2 or a.score >= self.config.relative_floor * top
            ]
        expanded = [a for a in res.articles if a.via == "citation"][:2]
        chosen = search[: self.config.max_sources - min(2, len(expanded))] + expanded
        chosen = chosen[: self.config.max_sources]
        return sorted(chosen, key=lambda r: (r.norm_rank, -r.score))

    def _retrieval_empty(self, res: RetrievalResult) -> bool:
        search = [a for a in res.articles if a.via == "search"]
        if not search:
            return True
        if res.debug.get("reranked"):
            return best_rerank_score(res) < self.config.min_rerank_score
        return False

    def _quotes(self, question: str, res: RetrievalResult) -> list[Quote]:
        """The rule(s) that answer the question by themselves: the chosen university's first,
        then (only if their rules were scored) national ones, picked by the model."""
        if res.quotes is None:
            res.quotes = self._find_quotes(question, res)
        return res.quotes

    def _find_quotes(self, question: str, res: RetrievalResult) -> list[Quote]:
        search = [a for a in res.articles if a.via == "search"]
        if not self.config.quote or not res.debug.get("reranked") or not search:
            return []
        local = [a for a in search if a.document.layer >= UNIVERSITY_LAYER]
        national = [a for a in search if a.document.layer < UNIVERSITY_LAYER]

        rules = _best_first(local)
        floor = max(self.config.min_quote_score, 0.8 * max((a.score for a in national), default=0))
        if not rules or rules[0][1] < floor:
            if any(a.score >= self.config.min_rerank_score for a in local):
                return []  # the university has a say in this: the model weighs both texts
            return self._choose(question, res, _best_first(national))
        if rules[0][1] < SURE_RULE and (picked := self._second_opinion(question, res, search)):
            return picked
        first = self._regulation_first(rules)
        if value := self._defined_value(first):
            return [first, value]
        q = fold(question)
        same = [
            r
            for r in rules
            if r[0].article.id == first[0].article.id and r[1] >= self.config.min_rerank_score
        ]
        if AMOUNT_Q_RE.search(q) and not _has_amount(first[2].text):
            # "Kaçı alınır?" and the best rule has no amount in it: the rule with the amount is
            # next to it, or in another article that fits about as well.
            if amount := next((r for r in same if _has_amount(r[2].text)), None):
                return [amount, first]
            near = [r for r in rules if r[1] >= max(self.config.min_quote_score, 0.8 * first[1])]
            if amount := next((r for r in near if _has_amount(r[2].text)), None):
                return [amount]
            return []  # quoting a rule without the amount would answer another question
        if LIST_Q_RE.search(q) and len(same) > 1:
            # Several rules of the article form the answer together; keep the regulation's order.
            place = {p.label or str(p.number): i for i, p in enumerate(first[0].article.paragraphs)}
            return sorted(same[:3], key=lambda r: place.get(r[2].para.split("/")[0], 99))
        if other := self._other_deadline(question, first, rules):
            return [first, other]
        if rules[0][0].document.doc_type == DocType.YONERGE and first is not rules[0]:
            return [first, rules[0]]  # the directive fits better: it has the details
        # A second rule only if it is just as relevant and says something else.
        more = [
            r
            for r in rules
            if r[1] >= max(0.8, 0.95 * first[1])
            and r[0].document.id == first[0].document.id
            and r[2].text not in first[2].text
            and first[2].text not in r[2].text
        ]
        quotes = [first, *more[:1]]
        if "basvur" in q:  # conditions for applying before those for graduating or staying
            quotes.sort(key=lambda r: "basvur" not in fold(r[2].text))
        return quotes

    def _fallback_rule(self, res: RetrievalResult) -> Quote | None:
        """The best university rule, for when nothing of the written answer could be verified."""
        if not self.config.quote or not res.debug.get("reranked"):
            return None
        local = [
            a for a in res.articles if a.via == "search" and a.document.layer >= UNIVERSITY_LAYER
        ]
        best = _best_first(local)[:1]
        return best[0] if best and best[0][1] >= self.config.min_quote_score else None

    def _other_deadline(self, question: str, first: Quote, rules: list[Quote]) -> Quote | None:
        """Another document that sets a different time limit for the same thing. The student must
        see both: following the longer one could cost them the right."""
        limits = _time_limits(first[2].text)
        if not limits or not WHEN_Q_RE.search(fold(question)):
            return None
        for r in rules:
            other = _time_limits(r[2].text)
            if (
                r[0].document.id != first[0].document.id
                and r[1] >= max(self.config.min_quote_score, 0.8 * first[1])
                and other
                and not other & limits
            ):
                return r
        return None

    @staticmethod
    def _regulation_first(rules: list[Quote]) -> Quote:
        """The Senate rules repeat or refer back to the regulation; when both fit about equally
        well, the regulation is the text to show."""
        first = rules[0]
        if first[0].document.doc_type != DocType.YONETMELIK:
            for r in rules:
                if r[0].document.doc_type == DocType.YONETMELIK and r[1] >= 0.9 * first[1]:
                    return r
        return first

    def _defined_value(self, quote: Quote) -> Quote | None:
        """ "Below YSAS you fail" does not tell the student anything unless the value of YSAS is
        shown with it. Finds "... (YSAS)=50" in the same document."""
        registry = getattr(self.retriever, "registry", None)
        doc = registry.documents.get(quote[0].document.id) if registry else None
        for short in dict.fromkeys(re.findall(r"\b[A-ZÇĞİÖŞÜ]{3,}\b", quote[2].text)):
            value = re.compile(rf"(?:[A-ZÇĞİÖŞÜ]\w*\s+){{1,6}}\({short}\)\s*=\s*\d+(?:[.,]\d+)?")
            if value.search(quote[2].text):
                return None  # the rule itself gives it
            for art in doc.articles if doc else []:
                for p in art.paragraphs:
                    if m := value.search(p.text):
                        hit = RetrievedArticle(art, quote[0].document, quote[0].score)
                        unit = QuoteUnit(p.label or str(p.number), f"… {m.group(0)} …")
                        return hit, quote[1], unit
        return None

    def _choose(self, question: str, res: RetrievalResult, rules: list[Quote]) -> list[Quote]:
        """National laws put many similar rules side by side, all scored near 1.0 (tezli/tezsiz,
        student/staff), so the reranker cannot single out the right one. The model picks it by
        number, checked by settle_choice(); the text shown is the rule itself. Nothing settled: the
        model answers as usual."""
        cands = self._candidates(rules)
        if not cands or cands[0][1] < self.config.min_quote_score:
            return []
        numbers = settle_choice(self._pick(question, res, cands), [s for _, s, _ in cands])
        res.debug["rule_choice"]["secim"] = numbers
        return [cands[n - 1] for n in numbers]

    def _second_opinion(
        self, question: str, res: RetrievalResult, arts: list[RetrievedArticle]
    ) -> list[Quote]:
        """The reranker is not sure of its best university rule: let the model pick too. Its pick
        counts under the same condition as in settle_choice(); otherwise the best rule stays."""
        cands = self._candidates(_best_first(arts), floor=0.05, limit=8)
        numbers = self._pick(question, res, cands) if len(cands) > 1 else []
        picked = [cands[n - 1] for n in numbers]
        if not picked or any(r.document.layer < UNIVERSITY_LAYER for r, _, _ in picked):
            return []
        if AMOUNT_Q_RE.search(fold(question)) and not any(
            _has_amount(u.text) for _, _, u in picked
        ):
            return []
        best = max(s for r, s, _ in cands if r.document.layer >= UNIVERSITY_LAYER)
        # settle_choice() with the best university rule in first place
        ok = settle_choice([2], [best, max(s for _, s, _ in picked)]) == [2]
        if ok and len(picked) == 1 and (value := self._defined_value(picked[0])):
            picked.append(value)
        return picked if ok else []

    def _pick(self, question: str, res: RetrievalResult, cands: list[Quote]) -> list[int]:
        """Numbers (from 1) of the at most two rules the model says answer the question."""
        listing = "\n\n".join(
            f"{n}. [{citation_label(r, u.para)}"
            + (f" – {r.article.title}" if r.article.title else "")
            + f"] {u.text}"
            for n, (r, _, u) in enumerate(cands, 1)
        )
        try:
            raw = self.llm.complete(
                [
                    ChatMessage("system", CHOOSE_SYSTEM),
                    ChatMessage("user", CHOOSE_TEMPLATE.format(rules=listing, question=question)),
                ],
                temperature=0.0,
                max_tokens=40,
                json_mode=True,
            )
            picked = _parse_json(raw).get("secim") or []
            numbers = [int(n) for n in (picked if isinstance(picked, list) else [picked])]
        except Exception as e:  # choosing is optional: fall back to a written answer
            log.warning("Kural seçimi başarısız: %s", e)
            numbers = []
        numbers = sorted([n for n in dict.fromkeys(numbers) if 1 <= n <= len(cands)][:2])
        res.debug["rule_choice"] = {
            "adaylar": [[citation_label(r, u.para), round(s, 3), u.text] for r, s, u in cands],
            "secim": numbers,
        }
        return numbers

    def _candidates(
        self, rules: list[Quote], floor: float | None = None, limit: int | None = None
    ) -> list[Quote]:
        """Best rules, each text once. Clauses of one paragraph are offered as the whole
        paragraph when several of them match: a list of conditions belongs together."""
        longest = self.config.max_quote_chars
        rules = [r for r in rules if r[1] >= (floor or self.config.min_rerank_score)]
        top = rules[: limit or self.config.rule_candidates]
        clauses = Counter((r.article.id, u.para.split("/")[0]) for r, _, u in top if "/" in u.para)
        out: list[Quote] = []
        seen: set[str] = set()
        for r, s, u in top:
            para = u.para.split("/")[0]
            if clauses[(r.article.id, para)] > 1:
                whole = whole_paragraph(r.article, para)
                if whole and len(whole) <= longest:
                    u = QuoteUnit(para, whole)
            # A fragment (table cell, list opening) is no rule on its own.
            cut = len(u.text) < 120 and not re.search(r"[.,;)”\"’]\s*\d*$", u.text)
            if u.text in seen or len(u.text) > longest or u.text.endswith(":") or cut:
                continue
            seen.add(u.text)
            out.append((r, s, u))
        return out

    def _quoted_answer(
        self,
        question: str,
        res: RetrievalResult,
        quotes: list[Quote],
        level: str | None,
        timings: dict[str, int],
    ) -> Answer:
        parts, checks = [], []
        cited: dict[str, tuple[RetrievedArticle, list[str]]] = {}
        for k, (r, _, u) in enumerate(quotes, 1):
            parts.append(f"“{u.text}” [{citation_label(r, u.para)}]")
            checks.append(SentenceCheck(u.text, [k], True, "alıntı", u.para))
            cited.setdefault(r.article.id, (r, []))[1].append(u.text)
        others = [r for r in self._select_sources(res) if r.article.id not in cited]
        where = (
            "Yönetmelikteki" if quotes[0][0].document.layer >= UNIVERSITY_LAYER else "Mevzuattaki"
        )
        text = f"{where} kural: " + "\n\n".join(parts)
        arts = [r for r, _ in cited.values()]
        return Answer(
            question=question,
            answer=text,
            raw_answer="",
            sources=[self._source_dict(r, True, "\n".join(t)) for r, t in cited.values()]
            + [self._source_dict(r, False) for r in others],
            cited=list(cited),
            confidence=0.6 + 0.4 * min(1.0, quotes[0][1]),
            not_found=False,
            warnings=self._source_warnings(arts, level) + _deadline_warning(quotes),
            sentences=checks,
            llm="alıntı",
            timings=timings,
            retrieval_debug=res.debug,
        )

    @staticmethod
    def _source_warnings(cited: list[RetrievedArticle], level: str | None) -> list[str]:
        warnings = []
        other = sorted(
            {
                LEVEL_TR.get(x, x)
                for r in cited
                if level and r.document.student_levels and level not in r.document.student_levels
                for x in r.document.student_levels
            }
        )
        if other:
            warnings.append(
                f"Seçtiğiniz program türü ({LEVEL_TR.get(str(level), level)}) için hüküm bulunamadı. "
                f"Bu cevaptaki kural şu düzey için geçerli: {', '.join(other)}."
            )
        if any(str(r.article.number).startswith("G") for r in cited):
            warnings.append(
                "Bu cevap geçici bir maddeye dayanıyor. Geçici maddeler belirli bir dönemi kapsar; "
                "kuralın sizin için hâlâ geçerli olup olmadığını öğrenci işlerine sorun."
            )
        if any("referans_tarihinden_sonra_degismis" in r.warnings for r in cited):
            warnings.append(
                "Atıf yapılan maddelerden en az biri giriş yılınızdan sonra değişmiş. Önceki metin sistemde "
                "yok; size hangi hükmün uygulanacağını (geçiş hükümleri) öğrenci işlerine sorun."
            )
        return warnings

    # --------------------------------------------------------------- prompting
    def _messages(
        self,
        question: str,
        sources: list[RetrievedArticle],
        profile: dict[str, Any],
        terms: dict[str, str] | None = None,
    ) -> list[ChatMessage]:
        prof = ""
        if terms:
            question += f" ({'; '.join(f'{k} = {v}' for k, v in terms.items())})"
        if profile.get("entry_year") or profile.get("level"):
            bits = []
            if profile.get("level"):
                bits.append(f"program türü: {LEVEL_TR.get(profile['level'], profile['level'])}")
            if profile.get("entry_year"):
                bits.append(f"giriş yılı: {profile['entry_year']}")
            prof = f"ÖĞRENCİ BİLGİSİ: {', '.join(bits)}\n\n"
        user = USER_TEMPLATE.format(
            context=build_context(sources, self.config.max_context_chars),
            profile=prof,
            question=question,
        )
        return [ChatMessage("system", SYSTEM_PROMPT), ChatMessage("user", user)]

    # --------------------------------------------------------------- verification
    def _check(
        self, raw_answer: str, sources: list[RetrievedArticle]
    ) -> tuple[list[SentenceCheck], str | None]:
        """Split a draft into sentences, verify them and fix citation paragraphs."""
        sentences: list[SentenceCheck] = []
        said: set[str] = set()
        for s in split_sentences(raw_answer):
            if FOREIGN_RE.search(s):
                continue  # Qwen sometimes slips into Chinese; the checks cannot read that
            plain = " ".join(re.findall(r"\w+", fold(TAG_RE.sub(" ", s))))
            if plain in said:
                continue  # the model repeated itself
            said.add(plain)
            tags = [int(m.group(1)) for m in TAG_RE.finditer(s)]
            tags = [k for k in dict.fromkeys(tags) if 1 <= k <= len(sources)]
            sentences.append(SentenceCheck(text=s, sources=tags, supported=None if tags else False,
                                           reason="" if tags else "kaynaksız"))  # fmt: skip

        for st in sentences:
            if not st.sources and is_advice(st.text):
                st.supported, st.reason = None, "tavsiye"

        conflict = None
        if self.config.verify and self.config.verifier != "none":
            try:
                conflict = self.verify(sentences, sources)
            except Exception as e:  # verification must never break answering
                log.warning("Doğrulama başarısız: %s", e)
            for st in sentences:
                quote_half_told_range(st, sources)
            for prev, cur in pairwise(sentences):
                if (
                    prev.supported is False
                    and prev.sources
                    and cur.supported is not False
                    and refers_back(cur.text)
                ):
                    cur.supported, cur.reason = False, DANGLING

        for st in sentences:
            if not st.sources or st.para:
                continue
            for k in st.sources:
                paras = sources[k - 1].article.paragraphs or []
                for m in TAG_RE.finditer(st.text):
                    if int(m.group(1)) != k or not m.group(2):
                        continue
                    # Advice cites no paragraph; a paragraph the article lacks is a guess.
                    known = {str(p.number) for p in paras} | {p.label for p in paras if p.label}
                    if is_advice(st.text) or m.group(2).lower() not in known:
                        st.text = retag(st.text, k, None)
        return sentences, conflict

    def verify(self, sentences: list[SentenceCheck], sources: list[RetrievedArticle]) -> str | None:
        """Marks each cited sentence supported/unsupported. Returns a conflict note, if any.

        hybrid: rule_supported() first (no LLM call), LLM judge for the rest; llm: judge only;
        rule: deterministic only.
        """
        to_check = [s for s in sentences if s.sources]
        mode = self.config.verifier
        if mode in ("hybrid", "rule"):
            for s in to_check:
                hit = _rule_match(s, sources)
                if hit:
                    k, para = hit
                    s.supported, s.reason = True, "kural"
                    if para:  # cite the paragraph the support was actually found in
                        s.para, s.text = para, retag(s.text, k, para)
                elif mode == "rule":
                    s.supported, s.reason = False, "kural"
            to_check = [s for s in to_check if s.supported is None]
        if not to_check or mode == "rule":
            return None
        used = sorted({k for s in to_check for k in s.sources})
        ctx = build_context([sources[k - 1] for k in used], self.config.max_context_chars)
        # Re-number tags to the reduced context.
        remap = {k: i for i, k in enumerate(used, 1)}
        lines = []
        for i, s in enumerate(to_check, 1):
            tags = "".join(f"[K{remap[k]}]" for k in s.sources)
            plain = TAG_RE.sub("", s.text).strip()
            lines.append(f"{i}. {plain} {tags}")
        raw = self.llm.complete(
            [
                ChatMessage("system", JUDGE_SYSTEM),
                ChatMessage("user", JUDGE_TEMPLATE.format(context=ctx, sentences="\n".join(lines))),
            ],
            temperature=0.0,
            max_tokens=400,
            json_mode=True,
        )
        data = _parse_json(raw)
        results = {
            int(r.get("no", 0)): bool(r.get("destekleniyor"))
            for r in data.get("sonuclar", [])
            if isinstance(r, dict)
        }
        for i, s in enumerate(to_check, 1):
            s.supported = results.get(i)
            if s.supported is None:
                s.reason = "hakem cevap vermedi"
        if data.get("celiski"):
            return str(data.get("celiski_aciklama") or "Kaynaklar arasında çelişki olabilir.")
        return None

    # --------------------------------------------------------------- main
    def answer(
        self,
        question: str,
        filters: dict[str, Any] | None = None,
        profile: dict[str, Any] | None = None,
        retrieval: RetrievalResult | None = None,
        raw_answer: str | None = None,
    ) -> Answer:
        t0 = time.time()
        filters, profile = self._request(filters, profile)
        level = profile.get("level")
        res = retrieval or self._retrieve(question, filters)
        profile = self._prompt_profile(profile, res)
        t_ret = time.time()
        sources = self._select_sources(res)
        timings = {"retrieval_ms": int((t_ret - t0) * 1000)}

        if self._retrieval_empty(res):
            return self._not_found(question, sources, timings, res, reason="getirme boş/ilgisiz")

        if raw_answer is None:
            if quotes := self._quotes(question, res):
                return self._quoted_answer(question, res, quotes, level, timings)
            raw_answer = self.llm.complete(
                self._messages(question, sources, profile, res.debug.get("official_terms")),
                temperature=0.0,
                max_tokens=self.config.max_tokens,
            )
        t_gen = time.time()
        timings["generation_ms"] = int((t_gen - t_ret) * 1000)
        if raw_answer.strip().upper().startswith("BULUNAMADI") or (
            "BULUNAMADI" in raw_answer.upper() and not TAG_RE.search(raw_answer)
        ):
            return self._not_found(
                question, sources, timings, res, "model kaynakta hüküm bulamadı", raw_answer
            )

        sentences, conflict = self._check(raw_answer, sources)
        timings["verification_ms"] = int((time.time() - t_gen) * 1000)
        repaired = False
        misused = _misused_sources(sentences)
        if self.config.repair and misused and len(misused) < len(sources):
            # The draft drew a rejected claim from these sources (e.g. a rule for another
            # programme type). Regenerate once without them; keep the result only if it
            # verifies better. Small models ignore "that sentence was wrong" follow-ups.
            t_rep = time.time()
            reduced = [r for k, r in enumerate(sources, 1) if k not in misused]
            try:
                retry = self.llm.complete(
                    self._messages(question, reduced, profile, res.debug.get("official_terms")),
                    temperature=0.0,
                    max_tokens=self.config.max_tokens,
                )
                if "BULUNAMADI" not in retry.upper():
                    s2, c2 = self._check(retry, reduced)
                    if _quality(s2) < _quality(sentences) and _quality(s2)[1] < 0:
                        raw_answer, sentences, conflict = retry, s2, c2
                        sources, repaired = reduced, True
            except Exception as e:  # repair is best effort
                log.warning("Cevap onarımı başarısız: %s", e)
            timings["repair_ms"] = int((time.time() - t_rep) * 1000)

        kept = (
            [s for s in sentences if s.sources and s.supported is not False]
            if self.config.verify
            else [s for s in sentences if s.sources]
        )
        advice = [s for s in sentences if s.reason == "tavsiye"]
        removed = len(sentences) - len(kept) - len(advice)
        if not kept or all(is_advice(s.text) for s in kept):
            # The model misreported its sources; a rule that fits is still a rule that fits.
            if rule := self._fallback_rule(res):
                return self._quoted_answer(question, res, [rule], level, timings)
            return self._not_found(
                question, sources, timings, res, "desteklenen cümle kalmadı", raw_answer
            )

        text, used = render_citations(" ".join(s.text for s in kept + advice), sources)
        checked = [s for s in sentences if s.sources]
        frac_supported = (
            sum(1 for s in checked if s.supported) / len(checked)
            if (checked and self.config.verify)
            else 0.5
        )
        top = max((a.score for a in res.articles if a.via == "search"), default=0.0)
        retr_conf = (
            (top if 0.0 <= top <= 1.0 else _sigmoid(top)) if res.debug.get("reranked") else 0.5
        )
        confidence = 0.6 * frac_supported + 0.4 * retr_conf

        warnings = []
        if repaired:
            warnings.append(
                "İlk taslaktaki kaynakla desteklenmeyen ifade nedeniyle cevap yeniden üretildi."
            )
        if removed:
            warnings.append(f"{removed} cümle kaynakla desteklenmediği için çıkarıldı.")
        if confidence < self.config.min_confidence:
            warnings.append("Güven düşük: cevabı mutlaka resmî kaynaktan doğrulayın.")
        if conflict:
            warnings.append(
                f"Çelişki uyarısı: {conflict} Üst norm (Kanun > Yönetmelik > Yönerge) esas alınmalıdır."
            )
        cited_sources = [sources[k - 1] for k in used]
        warnings += self._source_warnings(cited_sources, level)
        return Answer(
            question=question,
            answer=text,
            raw_answer=raw_answer,
            sources=[
                self._source_dict(r, k in used, _cited_paragraphs(kept, k, r))
                for k, r in enumerate(sources, 1)
            ],
            cited=[r.article.id for r in cited_sources],
            confidence=confidence,
            not_found=False,
            warnings=warnings,
            conflict=conflict,
            sentences=sentences,
            llm=self.llm.name,
            timings=timings,
            retrieval_debug=res.debug,
        )

    def _source_dict(
        self, r: RetrievedArticle, cited: bool, cited_text: str | None = None
    ) -> dict[str, Any]:
        d = r.to_dict()
        d["cited_text"] = cited_text
        d["cited"] = cited
        d["label"] = citation_label(r)
        return d

    def _not_found(
        self,
        question: str,
        sources: list[RetrievedArticle],
        timings: dict[str, int],
        res: RetrievalResult,
        reason: str,
        raw_answer: str = "",
    ) -> Answer:
        return Answer(
            question=question,
            answer=NOT_FOUND,
            raw_answer=raw_answer,
            sources=[self._source_dict(r, False) for r in sources[:3]],
            cited=[],
            confidence=0.0,
            not_found=True,
            warnings=[
                f"Neden: {reason}. Konu üniversitenize özgü olabilir; öğrenci işlerine danışın."
            ],
            llm=self.llm.name,
            timings=timings,
            retrieval_debug=res.debug,
        )

    def stream(
        self,
        question: str,
        filters: dict[str, Any] | None = None,
        profile: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yields {'type': 'sources'|'token'|'final', ...}. Tokens are the unverified draft; the
        final event carries the verified answer that replaces it."""
        filters, profile = self._request(filters, profile)
        t0 = time.time()
        res = self._retrieve(question, filters)
        t_ret = time.time()
        sources = self._select_sources(res)
        yield {"type": "sources", "sources": [self._source_dict(r, False) for r in sources]}
        draft = ""
        if not self._retrieval_empty(res) and not self._quotes(question, res):
            for chunk in self.llm.stream(
                self._messages(
                    question,
                    sources,
                    self._prompt_profile(profile, res),
                    res.debug.get("official_terms"),
                ),
                max_tokens=self.config.max_tokens,
            ):
                draft += chunk
                yield {"type": "token", "text": chunk}
        t_gen = time.time()
        final = self.answer(question, filters, profile, retrieval=res, raw_answer=draft or None)
        # answer() only sees precomputed retrieval/draft, so record the real stage times here.
        final.timings["retrieval_ms"] = int((t_ret - t0) * 1000)
        if "generation_ms" in final.timings:
            final.timings["generation_ms"] = int((t_gen - t_ret) * 1000)
        yield {"type": "final", "answer": final.to_dict()}
