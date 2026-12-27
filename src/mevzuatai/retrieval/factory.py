"""Wire a Retriever from settings + config files."""

from __future__ import annotations

from functools import lru_cache

from mevzuatai.core.config import Settings, load_yaml
from mevzuatai.graph.pipeline import load_graph
from mevzuatai.index.models import CrossEncoderReranker, SentenceTransformerEmbedder
from mevzuatai.index.pipeline import collection_name
from mevzuatai.index.qdrant_store import QdrantVectorStore
from mevzuatai.parse.pipeline import load_parsed
from mevzuatai.retrieval.retriever import (
    ArticleRegistry,
    RetrievalConfig,
    Retriever,
    SynonymExpander,
)


@lru_cache(maxsize=1)
def _registry(processed_dir: str) -> ArticleRegistry:
    from mevzuatai.core.config import get_settings

    registry = ArticleRegistry(load_parsed(get_settings()))
    configure_registry(registry, get_settings())
    return registry


def superseded_documents(settings: Settings) -> set[str]:
    return set(load_yaml("sources.yaml", settings.config_dir).get("superseded") or [])


def configure_registry(registry: ArticleRegistry, settings: Settings) -> None:
    """Apply the document rules of sources.yaml."""
    registry.superseded = superseded_documents(settings)
    registry.only_about = subject_documents(settings)


def subject_documents(settings: Settings) -> dict[str, list[str]]:
    cfg = load_yaml("sources.yaml", settings.config_dir)
    return {str(k): [str(w) for w in v] for k, v in (cfg.get("only_about") or {}).items()}


def default_config(settings: Settings) -> RetrievalConfig:
    app = load_yaml("app.yaml", settings.config_dir).get("retrieval", {})
    cfg = RetrievalConfig(embedder=settings.embedding_model)
    cfg.strategy = app.get("chunking", cfg.strategy)
    cfg.top_k_dense = app.get("top_k_dense", cfg.top_k_dense)
    cfg.top_k_sparse = app.get("top_k_sparse", cfg.top_k_sparse)
    cfg.final_k = app.get("top_k_rerank", cfg.final_k)
    cfg.citation_expansion = app.get("citation_expansion", cfg.citation_expansion)
    cfg.national_rules = app.get("national_rules", cfg.national_rules)
    cfg.dense = cfg.sparse = True
    if not app.get("hybrid", True):
        cfg.sparse = False
    cfg.rerank = app.get("rerank", cfg.rerank)
    return cfg


def build_retriever(
    settings: Settings,
    config: RetrievalConfig | None = None,
    registry: ArticleRegistry | None = None,
) -> Retriever:
    cfg = config or default_config(settings)
    return Retriever(
        config=cfg,
        store=QdrantVectorStore(settings.qdrant_url),
        registry=registry or _registry(str(settings.processed_dir)),
        embedder=SentenceTransformerEmbedder(cfg.embedder, settings.device) if cfg.dense else None,
        reranker=CrossEncoderReranker(settings.reranker_model, settings.device)
        if cfg.rerank
        else None,
        graph=load_graph(settings) if cfg.citation_expansion else None,
        synonyms=SynonymExpander.from_yaml(settings.config_dir / "synonyms.yaml"),
        collection=collection_name(cfg.strategy, cfg.embedder),
    )
