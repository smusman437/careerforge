"""Hybrid retrieval: BM25 + vector, fused with RRF, diversified with MMR (spec 8.2)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

RRF_K = 60
MMR_LAMBDA = 0.7


@dataclass
class Hit:
    chunk_id: str
    document_id: int
    doc_title: str
    doc_type: str
    heading: str | None
    text: str
    score: float
    bm25_rank: int | None
    vector_rank: int | None

    def to_dict(self) -> dict:
        return asdict(self)


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal Rank Fusion: sum of 1/(k + rank) with 1-based ranks."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return scores


def mmr(
    candidates: list[str],
    relevance: dict[str, float],
    vectors: dict[str, list[float]],
    k: int,
    lam: float = MMR_LAMBDA,
) -> list[str]:
    """Maximal Marginal Relevance selection over fused candidates."""
    if not candidates:
        return []
    max_rel = max(relevance.values()) or 1.0
    rel = {c: relevance[c] / max_rel for c in candidates}
    vecs = {c: np.asarray(v, dtype=np.float32) for c, v in vectors.items()}
    for c, v in vecs.items():
        n = np.linalg.norm(v)
        if n:
            vecs[c] = v / n
    selected: list[str] = []
    remaining = list(candidates)
    while remaining and len(selected) < k:
        best, best_score = None, -1e9
        for c in remaining:
            sim = 0.0
            if selected and c in vecs:
                sim = (
                    max(float(vecs[c] @ vecs[s]) for s in selected if s in vecs)
                    if any(s in vecs for s in selected)
                    else 0.0
                )
            score = lam * rel[c] - (1 - lam) * sim
            if score > best_score:
                best, best_score = c, score
        assert best is not None
        selected.append(best)
        remaining.remove(best)
    return selected
