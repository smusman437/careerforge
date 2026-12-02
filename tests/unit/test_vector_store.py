from __future__ import annotations

import pytest

from app.kb.vector_store import ChromaStore


@pytest.fixture
def store(tmp_path):
    return ChromaStore(str(tmp_path / "chroma"), collection="unit")


def test_chroma_add_query_get_delete_reset(store):
    assert store.query([1.0, 0.0, 0.0], 3) == []
    store.add(["a", "b", "c"], [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.7, 0.7, 0.0]])
    hits = store.query([1.0, 0.0, 0.0], 2)
    assert [h[0] for h in hits] == ["a", "c"]
    assert hits[0][1] == pytest.approx(1.0, abs=1e-4)
    got = store.get(["b"])
    assert got["b"] == pytest.approx([0.0, 1.0, 0.0])
    assert store.get([]) == {}
    store.delete(["a"])
    assert "a" not in [h[0] for h in store.query([1.0, 0.0, 0.0], 3)]
    store.reset()
    assert store.query([1.0, 0.0, 0.0], 3) == []


def test_chroma_persists_across_instances(tmp_path):
    path = str(tmp_path / "chroma")
    ChromaStore(path, collection="persist").add(["x"], [[0.0, 0.0, 1.0]])
    again = ChromaStore(path, collection="persist")
    assert again.query([0.0, 0.0, 1.0], 1)[0][0] == "x"
