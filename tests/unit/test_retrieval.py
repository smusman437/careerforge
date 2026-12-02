import pytest

from app.kb.bm25 import BM25Index
from app.kb.retrieval import mmr, rrf
from app.kb.vector_store import MemoryStore
from app.llm.mock_provider import hash_embed


def test_rrf_math():
    scores = rrf([["a", "b"], ["b", "c"]], k=60)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert max(scores, key=scores.get) == "b"


def test_mmr_diversity():
    vecs = {"a": [1.0, 0.0], "a2": [0.99, 0.01], "b": [0.0, 1.0]}
    rel = {"a": 1.0, "a2": 0.95, "b": 0.7}
    assert mmr(["a", "a2", "b"], rel, vecs, k=2, lam=0.5) == ["a", "b"]
    assert mmr(["a", "a2", "b"], rel, vecs, k=2, lam=1.0) == ["a", "a2"]


FIXTURE = [
    ("1", "Built REST APIs with FastAPI and pytest for billing"),
    ("2", "Organized Python workshops for students"),
    ("3", "Trained a sentiment classifier with scikit-learn"),
]


def test_bm25_only_ranking():
    idx = BM25Index()
    idx.rebuild(FIXTURE)
    assert idx.search("fastapi")[0][0] == "1"
    assert idx.search("zzz") == []


def test_vector_only_ranking():
    store = MemoryStore()
    store.add([i for i, _ in FIXTURE], [hash_embed(t) for _, t in FIXTURE])
    assert store.query(hash_embed("sentiment classifier"), 3)[0][0] == "3"
    store.delete(["3"])
    assert all(i != "3" for i, _ in store.query(hash_embed("sentiment classifier"), 3))


async def test_hybrid_fastapi_top3(seeded_ctx):
    hits = await seeded_ctx.kb.search("FastAPI", k=6)
    titles = [h.doc_title for h in hits[:3]]
    assert any("Second Brain" in t or "ShopSense" in t for t in titles)
    assert all(0 < h.score <= 1 for h in hits)
    assert hits[0].score == 1.0


async def test_hybrid_synonym_expansion(seeded_ctx):
    hits = await seeded_ctx.kb.search("postgres", k=3)
    assert any("PostgreSQL" in h.text for h in hits)


async def test_doc_type_filter(seeded_ctx):
    hits = await seeded_ctx.kb.search(
        "cover letter honest tests", k=6, exclude_types=["style_sample"]
    )
    assert all(h.doc_type != "style_sample" for h in hits)
    only = await seeded_ctx.kb.search("FastAPI", k=6, doc_types=["project"])
    assert only and all(h.doc_type == "project" for h in only)
