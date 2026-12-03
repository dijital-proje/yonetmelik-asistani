"""BM25 sparse vectors for Turkish (Qdrant sparse vectors with the IDF modifier).

Document weights carry the BM25 term-frequency saturation; Qdrant multiplies by IDF at query
time, so the dot product with a binary query vector is the BM25 score.

Tokenisation: Turkish-aware lowercasing + diacritic folding, then truncation to the first
5 characters ("F5 stemming"), a simple and well-performing stemmer for agglutinative Turkish.
"""

from __future__ import annotations

import re
import zlib
from collections import Counter
from collections.abc import Sequence

from mevzuatai.core.interfaces import SparseVector
from mevzuatai.core.text import fold

_TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "ve", "ile", "veya", "bu", "bir", "da", "de", "icin", "olan", "olarak", "ise", "gibi", "kadar",
    "ki", "mi", "mu", "ne", "o", "su", "her", "daha", "en", "cok", "ya", "hem", "ancak", "uzere",
    "dair", "iliskin", "gore", "sonra", "once", "tarafindan", "olup", "edilir", "eder", "olmak",
}  # fmt: skip


def tokenize(text: str, prefix_len: int = 5) -> list[str]:
    toks = _TOKEN.findall(fold(text))
    return [t[:prefix_len] for t in toks if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def _index(tok: str) -> int:
    return zlib.crc32(tok.encode()) & 0x7FFFFFFF


class BM25SparseEncoder:
    name = "bm25-tr-f5"

    def __init__(self, k1: float = 1.2, b: float = 0.75, avgdl: float = 120.0) -> None:
        self.k1, self.b, self.avgdl = k1, b, avgdl

    def fit(self, texts: Sequence[str]) -> BM25SparseEncoder:
        lens = [len(tokenize(t)) for t in texts]
        self.avgdl = (sum(lens) / len(lens)) if lens else self.avgdl
        return self

    def encode_documents(self, texts: Sequence[str]) -> list[SparseVector]:
        out = []
        for t in texts:
            toks = tokenize(t)
            dl = len(toks) or 1
            tf = Counter(toks)
            weights: dict[int, float] = {}
            for tok, f in tf.items():
                w = f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
                i = _index(tok)  # hash collisions are merged
                weights[i] = weights.get(i, 0.0) + float(w)
            out.append(SparseVector(indices=list(weights), values=list(weights.values())))
        return out

    def encode_query(self, text: str) -> SparseVector:
        idx = sorted({_index(t) for t in tokenize(text)})
        return SparseVector(indices=idx, values=[1.0] * len(idx))
