"""Lazily constructed singletons shared by API routes."""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Any

from sqlalchemy.orm import sessionmaker

from mevzuatai.core.config import Settings, get_settings, load_yaml
from mevzuatai.db import DocumentState, session_factory
from mevzuatai.generation.answer import AnswerService, GenerationConfig
from mevzuatai.generation.llm import build_llm
from mevzuatai.parse.pipeline import load_parsed
from mevzuatai.retrieval.factory import build_retriever, superseded_documents
from mevzuatai.retrieval.retriever import ArticleRegistry

_lock = threading.Lock()


class Services:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.registry = ArticleRegistry(load_parsed(settings))
        self.registry.superseded = superseded_documents(settings)
        self._answer: AnswerService | None = None
        self._db: sessionmaker | None = None
        self.app_cfg: dict[str, Any] = load_yaml("app.yaml", settings.config_dir)
        self.refresh_publication()

    @property
    def db(self) -> sessionmaker:
        if self._db is None:
            self._db = session_factory(self.settings.database_url)
        return self._db

    def refresh_publication(self) -> None:
        try:
            with self.db() as s:
                self.registry.unpublished = {
                    r.document_id for r in s.query(DocumentState).filter_by(published=False)
                }
        except Exception:  # DB may be down in offline/dev mode
            self.registry.unpublished = set()

    @property
    def answer_service(self) -> AnswerService:
        with _lock:
            if self._answer is None:
                gen = self.app_cfg.get("generation", {})
                self._answer = AnswerService(
                    build_retriever(self.settings, registry=self.registry),
                    build_llm(self.settings),
                    GenerationConfig(
                        verify=gen.get("verify", True),
                        min_confidence=gen.get("min_confidence", 0.35),
                    ),
                )
            return self._answer

    def reload(self) -> None:
        """After re-indexing or document changes."""
        with _lock:
            self.registry = ArticleRegistry(load_parsed(self.settings))
            self._answer = None
        self.refresh_publication()


@lru_cache(maxsize=1)
def get_services() -> Services:
    return Services(get_settings())
