"""Vector store abstraction with Chroma and in-memory (numpy + SQLite) backends."""

from __future__ import annotations

import json
from typing import Protocol

import numpy as np
from sqlalchemy import Column, MetaData, String, Table, Text, delete, insert, select
from sqlalchemy.engine import Engine


class VectorStore(Protocol):
    def add(self, ids: list[str], vectors: list[list[float]]) -> None: ...
    def delete(self, ids: list[str]) -> None: ...
    def query(self, vector: list[float], k: int) -> list[tuple[str, float]]: ...
    def get(self, ids: list[str]) -> dict[str, list[float]]: ...
    def reset(self) -> None: ...


_meta = MetaData()
vectors_table = Table(
    "vectors",
    _meta,
    Column("id", String(64), primary_key=True),
    Column("vec", Text, nullable=False),
)


class MemoryStore:
    """Numpy cosine search; vectors persisted to SQLite so restarts keep the index."""

    def __init__(self, engine: Engine | None = None):
        self.engine = engine
        self._vecs: dict[str, np.ndarray] = {}
        if engine is not None:
            _meta.create_all(engine)
            with engine.connect() as conn:
                for row in conn.execute(select(vectors_table)):
                    self._vecs[row.id] = np.asarray(json.loads(row.vec), dtype=np.float32)

    def add(self, ids: list[str], vectors: list[list[float]]) -> None:
        for i, v in zip(ids, vectors, strict=True):
            self._vecs[i] = np.asarray(v, dtype=np.float32)
        if self.engine is not None and ids:
            with self.engine.begin() as conn:
                conn.execute(delete(vectors_table).where(vectors_table.c.id.in_(ids)))
                conn.execute(
                    insert(vectors_table),
                    [
                        {"id": i, "vec": json.dumps([round(float(x), 6) for x in v])}
                        for i, v in zip(ids, vectors, strict=True)
                    ],
                )

    def delete(self, ids: list[str]) -> None:
        for i in ids:
            self._vecs.pop(i, None)
        if self.engine is not None and ids:
            with self.engine.begin() as conn:
                conn.execute(delete(vectors_table).where(vectors_table.c.id.in_(ids)))

    def query(self, vector: list[float], k: int) -> list[tuple[str, float]]:
        if not self._vecs:
            return []
        ids = list(self._vecs)
        mat = np.stack([self._vecs[i] for i in ids])
        q = np.asarray(vector, dtype=np.float32)
        qn = q / (np.linalg.norm(q) or 1.0)
        norms = np.linalg.norm(mat, axis=1)
        norms[norms == 0] = 1.0
        sims = (mat @ qn) / norms
        order = np.argsort(-sims)[:k]
        return [(ids[i], float(sims[i])) for i in order]

    def get(self, ids: list[str]) -> dict[str, list[float]]:
        return {i: self._vecs[i].tolist() for i in ids if i in self._vecs}

    def reset(self) -> None:
        self._vecs.clear()
        if self.engine is not None:
            with self.engine.begin() as conn:
                conn.execute(delete(vectors_table))


class ChromaStore:
    """Persistent ChromaDB collection using cosine distance and our own embeddings.

    Collection name includes embedding size (`careerforge_d1536`) so switching
    from mock (512-d) to OpenAI (1536-d) does not collide with the old index.
    """

    def __init__(self, path: str, collection: str = "careerforge"):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self.client = chromadb.PersistentClient(
            path=path, settings=ChromaSettings(anonymized_telemetry=False)
        )
        self.base = collection
        self.name = collection
        self.col = None
        self._dim: int | None = None

    def _open(self, dim: int):
        name = f"{self.base}_d{dim}"
        if self.col is not None and self._dim == dim:
            return self.col
        self.name = name
        self._dim = dim
        self.col = self.client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine", "embedding_dim": dim}
        )
        return self.col

    def add(self, ids: list[str], vectors: list[list[float]]) -> None:
        if not ids:
            return
        dim = len(vectors[0])
        col = self._open(dim)
        try:
            col.upsert(ids=ids, embeddings=np.asarray(vectors, dtype=np.float32))
        except Exception as exc:
            if "dimension" not in str(exc).lower():
                raise
            self.client.delete_collection(self.name)
            self.col = None
            self._open(dim).upsert(ids=ids, embeddings=np.asarray(vectors, dtype=np.float32))

    def delete(self, ids: list[str]) -> None:
        if not ids or self.col is None:
            return
        self.col.delete(ids=ids)

    def query(self, vector: list[float], k: int) -> list[tuple[str, float]]:
        col = self._open(len(vector))
        n = col.count()
        if n == 0:
            return []
        res = col.query(
            query_embeddings=np.asarray([vector], dtype=np.float32), n_results=min(k, n)
        )
        ids = res["ids"][0]
        dists = (res.get("distances") or [[0.0] * len(ids)])[0]
        return [(i, 1.0 - float(d)) for i, d in zip(ids, dists, strict=False)]

    def get(self, ids: list[str]) -> dict[str, list[float]]:
        if not ids or self.col is None:
            return {}
        res = self.col.get(ids=ids, include=["embeddings"])
        embs = res.get("embeddings")
        if embs is None:
            return {}
        return {i: list(map(float, e)) for i, e in zip(res["ids"], embs, strict=False)}

    def reset(self) -> None:
        for item in self.client.list_collections():
            name = item if isinstance(item, str) else getattr(item, "name", str(item))
            if name == self.base or name.startswith(f"{self.base}_d"):
                self.client.delete_collection(name)
        self.col = None
        self._dim = None
