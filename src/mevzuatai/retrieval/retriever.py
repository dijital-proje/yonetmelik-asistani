"""M4 retrieval pipeline.

query -> synonym expansion -> dense + sparse search (filters) -> RRF fusion -> article
aggregation -> cross-encoder rerank -> citation expansion -> norm-hierarchy tagging.
Each stage can be switched off for the ablation study (AR-1..AR-3, M10).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from mevzuatai.core.interfaces import Embedder, GraphStore, Reranker, SparseEncoder, VectorStore
from mevzuatai.core.models import (
    NORM_RANK,
    UNIVERSITY_LAYER,
    Article,
    Document,
    EdgeType,
    ParsedDocument,
)
from mevzuatai.core.text import fold
from mevzuatai.index.chunking import header
from mevzuatai.index.sparse import BM25SparseEncoder
from mevzuatai.retrieval.quotes import QuoteUnit, quote_units
from mevzuatai.retrieval.temporal import transitional_dates

RRF_K = 60
NATIONAL_ARTICLES = 3  # the same for national articles
QUOTED_ARTICLES = 4  # best university articles whose single rules are scored too


@dataclass
class RetrievalConfig:
    strategy: str = "article"
    embedder: str = "BAAI/bge-m3"
    dense: bool = True
    sparse: bool = True
    rerank: bool = True
    citation_expansion: bool = True
    synonyms: bool = True
    date_filter: bool = True
    top_k_dense: int = 40
    top_k_sparse: int = 40
    rerank_candidates: int = 24
    final_k: int = 8
    max_expansion: int = 4
    national_rules: bool = False  # score single rules of national articles too (D-028)
    # M13 (D-035): transitional articles whose dates have all passed. off | warn | demote
    expired_transitional: str = "warn"
    demote_factor: float = 0.5
    today: str | None = None  # ISO date; None = the real date (fixed in experiments)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RetrievalConfig:
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class RetrievedArticle:
    article: Article
    document: Document
    score: float
    via: str = "search"  # search | citation
    cited_from: str | None = None
    chunk_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    passage: str | None = None  # best-matching chunk text (without its header line)
    rules: list[tuple[float, QuoteUnit]] = field(default_factory=list)  # best first

    @property
    def norm_rank(self) -> int:
        # Any university document ranks below every national one, faculty documents last.
        below = max(0, self.document.layer - UNIVERSITY_LAYER + 1)
        return NORM_RANK[self.document.doc_type] + below * len(NORM_RANK)

    @property
    def citation_label(self) -> str:
        return f"{self.document.short_name}, md. {self.article.display_number}"

    def to_dict(self) -> dict[str, Any]:
        a, d = self.article, self.document
        return {
            "article_id": a.id,
            "document_id": d.id,
            "document_title": d.title,
            "short_name": d.short_name,
            "number": a.number,
            "display_number": a.display_number,
            "title": a.title,
            "text": a.text,
            "layer": d.layer,
            "doc_type": d.doc_type.value,
            "institution": d.institution,
            "source_url": d.source_url,
            "page": a.page_start,
            "page_end": a.page_end,
            "bbox": a.bbox,
            "valid_from": a.valid_from.isoformat() if a.valid_from else None,
            "repealed": a.repealed,
            "score": round(self.score, 4),
            "via": self.via,
            "cited_from": self.cited_from,
            "warnings": self.warnings,
        }


@dataclass
class RetrievalResult:
    query: str
    expanded_query: str
    articles: list[RetrievedArticle]
    debug: dict[str, Any] = field(default_factory=dict)
    quotes: list[Any] | None = None  # rules chosen for quoting, once decided (generation)

    def hierarchy_sorted(self) -> list[RetrievedArticle]:
        """Higher norms first (Kanun > CB kararı > yönetmelik > ...), relevance within a layer."""
        return sorted(self.articles, key=lambda r: (r.norm_rank, -r.score))


class SynonymExpander:
    """Adds legal terms to student wording. A plain string value (instead of a list) means the
    two are the same thing ("vize" = "ara sınav"): the word is then replaced, because the
    reranker does not know the colloquial word and scores the right rule too low with it."""

    def __init__(self, mapping: dict[str, list[str] | str]) -> None:
        def pattern(k: str) -> re.Pattern[str]:
            return re.compile(rf"(?<![a-z0-9]){re.escape(fold(k))}(?![a-z0-9])")

        self.rules = [(pattern(k), v) for k, v in mapping.items() if isinstance(v, list)]
        self.same = {fold(k): v for k, v in mapping.items() if isinstance(v, str)}

    @classmethod
    def from_yaml(cls, path: Path) -> SynonymExpander:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(
            {str(k): v if isinstance(v, str) else [str(x) for x in v] for k, v in data.items()}
        )

    def standardize(self, query: str) -> tuple[str, dict[str, str]]:
        """Replace colloquial words by the official term; returns the replacements made."""
        parts = re.split(r"(\w+)", query)  # odd positions are words
        out, used, i = "", {}, 0
        while i < len(parts):
            for width in (3, 1):  # "vize sınavı" before "vize"
                phrase = "".join(parts[i : i + width])
                term = self.same.get(fold(phrase)) if i % 2 else None
                if term and i + width <= len(parts):
                    used[phrase] = term
                    out += term
                    i += width
                    break
            else:
                out += parts[i]
                i += 1
        return out, used

    def expand(self, query: str) -> tuple[str, list[str]]:
        query, _ = self.standardize(query)
        q = fold(query)
        added: list[str] = []
        for pat, terms in self.rules:
            if pat.search(q):
                added += [t for t in terms if fold(t) not in q and t not in added]
        return (f"{query} ({'; '.join(added)})" if added else query), added


class ArticleRegistry:
    def __init__(self, docs: list[ParsedDocument]) -> None:
        self.articles: dict[str, tuple[Document, Article]] = {
            a.id: (d.document, a) for d in docs for a in d.articles
        }
        self.documents = {d.document.id: d for d in docs}
        self.unpublished: set[str] = set()

    def get(self, article_id: str) -> tuple[Document, Article] | None:
        hit = self.articles.get(article_id)
        if hit is None or hit[0].id in self.unpublished:
            return None
        return hit


def _date_int(d: date | None) -> int | None:
    return int(d.strftime("%Y%m%d")) if d else None


class Retriever:
    def __init__(
        self,
        config: RetrievalConfig,
        store: VectorStore,
        registry: ArticleRegistry,
        embedder: Embedder | None = None,
        sparse_encoder: SparseEncoder | None = None,
        reranker: Reranker | None = None,
        graph: GraphStore | None = None,
        synonyms: SynonymExpander | None = None,
        collection: str | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.registry = registry
        self.embedder = embedder
        self.sparse_encoder = sparse_encoder or BM25SparseEncoder()
        self.reranker = reranker
        self.graph = graph
        self.synonyms = synonyms
        self.collection = collection or ""

    # ------------------------------------------------------------------ helpers
    def _filters(self, filters: dict[str, Any] | None) -> dict[str, Any]:
        f = dict(filters or {})
        ref = f.pop("ref_date", None)
        if ref and self.config.date_filter:
            f["ref_date"] = _date_int(ref) if isinstance(ref, date) else int(ref)
        f.setdefault("exclude_repealed", True)
        # Without a chosen university only national documents are searched: another university's
        # rules must never answer a student's question. Naming institutions overrides this.
        if not f.get("institutions") and not f.get("document_ids"):
            f["university"] = f.get("university") or ""
        else:
            f.pop("university", None)
        return f

    @staticmethod
    def _rrf(rankings: list[list[str]]) -> dict[str, float]:
        scores: dict[str, float] = {}
        for ranking in rankings:
            for r, cid in enumerate(ranking):
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + r + 1)
        return scores

    # ------------------------------------------------------------------ main
    def retrieve(self, query: str, filters: dict[str, Any] | None = None) -> RetrievalResult:
        cfg = self.config
        expanded, added = (
            self.synonyms.expand(query) if (cfg.synonyms and self.synonyms) else (query, [])
        )
        f = self._filters(filters)
        debug: dict[str, Any] = {
            "synonyms": added,
            "filters": f,
            "today": self._today().isoformat(),
        }
        if cfg.synonyms and self.synonyms and (same := self.synonyms.standardize(query)[1]):
            debug["official_terms"] = same

        rankings: list[list[str]] = []
        payloads: dict[str, dict[str, Any]] = {}
        if cfg.dense and self.embedder is not None:
            hits = self.store.search_dense(
                self.collection, self.embedder.embed_query(expanded), cfg.top_k_dense, f
            )
            rankings.append([h.id for h in hits])
            payloads.update({h.id: h.payload for h in hits})
        if cfg.sparse:
            hits = self.store.search_sparse(
                self.collection, self.sparse_encoder.encode_query(expanded), cfg.top_k_sparse, f
            )
            rankings.append([h.id for h in hits])
            payloads.update({h.id: h.payload for h in hits})
        fused = self._rrf(rankings)
        chunk_order = sorted(fused, key=lambda c: -fused[c])
        debug["candidates"] = len(chunk_order)

        rules: dict[str, list[tuple[float, QuoteUnit]]] = {}
        # Article aggregation (best chunk per article).
        art_scores: dict[str, float] = {}
        art_chunks: dict[str, list[str]] = {}
        for cid in chunk_order:
            aid = payloads[cid]["article_id"]
            if self.registry.get(aid) is None:
                continue
            art_chunks.setdefault(aid, []).append(cid)
            art_scores.setdefault(aid, fused[cid])
        ranked = sorted(art_scores, key=lambda a: -art_scores[a])

        if cfg.rerank and self.reranker is not None and ranked:
            cands = ranked[: cfg.rerank_candidates]
            passages = []
            for aid in cands:
                doc, art = self.registry.get(aid)  # type: ignore[misc]
                best_chunk = payloads[art_chunks[aid][0]]["text"]
                passages.append(best_chunk[:2000])
            # Rerank with the expanded query so that synonym terms (student framing) count.
            scores = self.reranker.score(expanded, passages)
            art_scores = dict(zip(cands, scores, strict=True))
            ranked = sorted(cands, key=lambda a: -art_scores[a])
            debug["reranked"] = len(cands)
            local = [a for a in ranked if self._is_local(a)][:QUOTED_ARTICLES]
            rules = self._score_rules(expanded, local)
            for aid, scored in rules.items():
                art_scores[aid] = max(art_scores[aid], scored[0][0])
            debug["university_rules"] = sorted(
                (
                    (round(s, 3), f"{aid.split(':')[-1]}/{u.para}", u.text[:160])
                    for aid, scored in rules.items()
                    for s, u in scored[:3]
                ),
                reverse=True,
            )[:8]
            if cfg.national_rules:
                # Used for quoting only: ranking and the refusal threshold keep the article score.
                national = [a for a in ranked if not self._is_local(a)][:NATIONAL_ARTICLES]
                rules |= self._score_rules(expanded, national)
            ranked = sorted(cands, key=lambda a: -art_scores[a])

        expired = self._expired(
            ranked[: max(cfg.final_k, cfg.rerank_candidates)], f.get("ref_date")
        )
        if cfg.expired_transitional == "demote" and expired:
            for aid in expired:
                art_scores[aid] *= cfg.demote_factor
            ranked = sorted(ranked, key=lambda a: -art_scores[a])
            debug["demoted_transitional"] = sorted(expired)

        results: list[RetrievedArticle] = []
        for aid in ranked[: cfg.final_k]:
            doc, art = self.registry.get(aid)  # type: ignore[misc]
            chunks = art_chunks.get(aid, [])
            best = payloads[chunks[0]]["text"] if chunks else None
            results.append(
                RetrievedArticle(
                    art,
                    doc,
                    art_scores[aid],
                    chunk_ids=chunks,
                    passage=best.split("\n", 1)[-1] if best else None,
                    rules=rules.get(aid, []),
                )
            )

        if cfg.citation_expansion and self.graph is not None:
            results += self._expand(results, f)

        ref = f.get("ref_date")
        for r in results:
            if ref and r.article.valid_from and _date_int(r.article.valid_from) > ref:
                r.warnings.append("referans_tarihinden_sonra_degismis")
            if cfg.expired_transitional != "off":
                st = self._transitional_status(r.article)
                if st:
                    r.warnings.append(f"gecici_{st}")
        return RetrievalResult(query, expanded, results, debug)

    def _today(self) -> date:
        return date.fromisoformat(self.config.today) if self.config.today else date.today()

    def _transitional_status(self, article: Article) -> str | None:
        td = transitional_dates(article)
        return td.status(self._today()) if td else None

    def _expired(self, aids: list[str], ref: int | None) -> set[str]:
        """Fully expired transitional articles, unless the student's reference date falls
        within their time (then the article may still be the one that applies to them)."""
        out = set()
        for aid in aids:
            hit = self.registry.get(aid)
            if hit is None:
                continue
            td = transitional_dates(hit[1])
            if td is None or td.status(self._today()) != "suresi_doldu":
                continue
            last = max([*td.deadlines, *(date(b, 8, 31) for _, b in td.years)])
            if ref is not None and ref <= int(last.strftime("%Y%m%d")):
                continue
            out.add(aid)
        return out

    def _score_rules(
        self, query: str, articles: list[str]
    ) -> dict[str, list[tuple[float, QuoteUnit]]]:
        """Score every single rule of these articles. One university article holds many
        unrelated rules, so its overall score says little about the rule that was asked for."""
        assert self.reranker is not None
        pairs: list[tuple[str, QuoteUnit]] = []
        passages: list[str] = []
        for aid in articles:
            doc, art = self.registry.get(aid)  # type: ignore[misc]
            title = f" – {art.title}" if art.title else ""
            for u in quote_units(art):
                pairs.append((aid, u))
                passages.append(
                    f"{doc.short_name}, md. {art.display_number}{title}\n{u.text}"[:2000]
                )
        if not pairs:
            return {}
        out: dict[str, list[tuple[float, QuoteUnit]]] = {}
        for (aid, u), s in zip(pairs, self.reranker.score(query, passages), strict=True):
            out.setdefault(aid, []).append((float(s), u))
        for scored in out.values():
            scored.sort(key=lambda x: -x[0])
        return out

    def _is_local(self, aid: str) -> bool:
        hit = self.registry.get(aid)
        return hit is not None and hit[0].layer >= UNIVERSITY_LAYER

    def _expand(self, results: list[RetrievedArticle], f: dict[str, Any]) -> list[RetrievedArticle]:
        assert self.graph is not None
        have = {r.article.id for r in results}
        extra: list[RetrievedArticle] = []
        for r in results:
            for e in self.graph.neighbors(
                r.article.id, [EdgeType.ATIF_YAPAR, EdgeType.DAYANAGIDIR]
            ):
                if not e.target or e.target in have:
                    continue
                hit = self.registry.get(e.target)
                if hit is None or hit[1].repealed:
                    continue
                if f.get("layers") and hit[0].layer not in f["layers"]:
                    continue
                if (
                    hit[0].layer >= UNIVERSITY_LAYER
                    and "university" in f
                    and hit[0].institution != f["university"]
                ):
                    continue
                have.add(e.target)
                extra.append(
                    RetrievedArticle(
                        hit[1], hit[0], r.score * 0.5, via="citation", cited_from=r.article.id
                    )
                )
                if len(extra) >= self.config.max_expansion:
                    return extra
        return extra


def passage_for(doc: ParsedDocument, a: Article) -> str:
    return f"{header(doc, a)}\n{a.text}"


def load_index_meta(settings_data_dir: Path, collection: str) -> dict[str, Any]:
    p = settings_data_dir / "index" / f"{collection}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
