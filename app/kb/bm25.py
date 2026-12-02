"""In-memory BM25 index, rebuilt from SQLite chunks on startup and after changes."""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from app.textutil import STOPWORDS, stem

_TOK = re.compile(r"[a-z0-9+#/]+")


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOK.findall(text.lower()) if t not in STOPWORDS]


class BM25Index:
    def __init__(self) -> None:
        self.ids: list[str] = []
        self._bm25: BM25Okapi | None = None

    def rebuild(self, items: list[tuple[str, str]]) -> None:
        """items: list of (chunk_id, text)."""
        self.ids = [i for i, _ in items]
        corpus = [tokenize(t) for _, t in items]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        if self._bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        scores = self._bm25.get_scores(q)
        ranked = sorted(range(len(self.ids)), key=lambda i: -scores[i])
        return [(self.ids[i], float(scores[i])) for i in ranked[:k] if scores[i] > 0]
