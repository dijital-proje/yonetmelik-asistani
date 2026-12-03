"""Dense embedders and rerankers (sentence-transformers), loaded lazily and cached."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Any

log = logging.getLogger(__name__)

# Model-specific instruction prefixes (E5 requires them; BGE-M3 does not).
PREFIXES: dict[str, tuple[str, str]] = {
    "intfloat/multilingual-e5-large": ("query: ", "passage: "),
    "intfloat/multilingual-e5-base": ("query: ", "passage: "),
}


def resolve_device(device: str = "auto") -> str:
    if device != "auto":
        return device
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
    except ImportError:
        pass
    return "cpu"


@lru_cache(maxsize=4)
def _load_st(name: str, device: str) -> Any:
    from sentence_transformers import SentenceTransformer

    log.info("Embedding modeli yükleniyor: %s (%s)", name, device)
    model = SentenceTransformer(name, device=device)
    # Chunks are sized to ~512 tokens; a shorter max length avoids padding to 8192 (bge-m3).
    model.max_seq_length = min(int(model.max_seq_length or 512), 512)
    return model


@lru_cache(maxsize=2)
def _load_ce(name: str, device: str) -> Any:
    from sentence_transformers import CrossEncoder

    log.info("Reranker yükleniyor: %s (%s)", name, device)
    return CrossEncoder(name, device=device, max_length=512)


class SentenceTransformerEmbedder:
    def __init__(self, name: str, device: str = "auto", batch_size: int = 16) -> None:
        self.name = name
        self.device = resolve_device(device)
        self.batch_size = batch_size
        self.query_prefix, self.doc_prefix = PREFIXES.get(name, ("", ""))
        self._dim: int | None = None

    @property
    def model(self) -> Any:
        return _load_st(self.name, self.device)

    @property
    def dim(self) -> int:
        if self._dim is None:
            self._dim = int(self.model.get_sentence_embedding_dimension())
        return self._dim

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vecs = self.model.encode(
            [self.doc_prefix + t for t in texts],
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 64,
        )
        return [v.tolist() for v in vecs]

    def embed_query(self, text: str) -> list[float]:
        v = self.model.encode([self.query_prefix + text], normalize_embeddings=True)[0]
        return [float(x) for x in v]


class CrossEncoderReranker:
    def __init__(self, name: str, device: str = "auto") -> None:
        self.name = name
        self.device = resolve_device(device)

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        model = _load_ce(self.name, self.device)
        scores = model.predict([(query, p) for p in passages], batch_size=16)
        return [float(s) for s in scores]
