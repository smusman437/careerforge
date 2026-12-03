"""Knowledge-base service: ingest, delete, list, seed, and hybrid search.

CLI: `python -m app.kb.service --seed` loads the sample career data.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.scoring import usage_doc_type
from app.kb.bm25 import BM25Index
from app.kb.chunking import chunk_text
from app.kb.parsing import split_front_matter
from app.kb.retrieval import Hit, mmr, rrf
from app.kb.taxonomy import Taxonomy
from app.kb.vector_store import VectorStore
from app.llm.base import LLMProvider
from app.models import Chunk, Document, Prefs

GENERIC_HEADINGS = {
    "skills",
    "education",
    "tools",
    "result",
    "results",
    "certificates",
    "languages",
    "what i built",
    "problem and approach",
    "work experience",
    "achievements and volunteering",
    "summary",
    "projects",
    "experience",
    "cv summary and skills",
}


class KBService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        store: VectorStore,
        provider: LLMProvider,
        tax: Taxonomy,
        samples_dir: str = "./data/samples",
    ):
        self.sessions = sessions
        self.store = store
        self.provider = provider
        self.tax = tax
        self.samples_dir = Path(samples_dir)
        self.bm25 = BM25Index()
        self._chunks: dict[str, dict] = {}
        self.refresh()

    # ---- index maintenance ----
    def refresh(self) -> None:
        """Reload the chunk cache and rebuild BM25 from SQLite."""
        with self.sessions() as s:
            rows = s.execute(
                select(Chunk, Document.title).join(Document, Chunk.document_id == Document.id)
            ).all()
        self._chunks = {
            c.id: {
                "chunk_id": c.id,
                "document_id": c.document_id,
                "doc_title": title,
                "doc_type": c.doc_type,
                "heading": c.heading,
                "text": c.text,
            }
            for c, title in rows
        }
        self.bm25.rebuild([(cid, self._index_text(c)) for cid, c in self._chunks.items()])

    def _index_text(self, c: dict) -> str:
        return self.tax.expand(f"{c['doc_title']} {c['heading'] or ''} {c['text']}")

    async def ingest(
        self, title: str, doc_type: str, text: str, filename: str | None = None
    ) -> Document:
        fm = split_front_matter(text)
        text = fm.text.strip()
        title = (title or fm.title or filename or "Untitled").strip()[:300]
        doc_type = doc_type or fm.doc_type or "note"
        pieces = chunk_text(text)
        with self.sessions() as s:
            doc = Document(
                title=title,
                doc_type=doc_type,
                filename=filename,
                char_count=len(text),
                chunk_count=len(pieces),
            )
            s.add(doc)
            s.flush()
            chunk_rows = [
                Chunk(
                    id=f"{doc.id}:{p.ord}",
                    document_id=doc.id,
                    ord=p.ord,
                    heading=p.heading,
                    text=p.text,
                    doc_type=usage_doc_type(doc_type, p.heading, p.text),
                )
                for p in pieces
            ]
            s.add_all(chunk_rows)
            s.commit()
            ids = [c.id for c in chunk_rows]
            embed_texts = [
                self.tax.expand(f"{title} {c.heading or ''} {c.text}") for c in chunk_rows
            ]
        if ids:
            vectors = await self.provider.embed(embed_texts)
            self.store.add(ids, vectors)
        self.refresh()
        return doc

    def delete(self, doc_id: int) -> bool:
        with self.sessions() as s:
            doc = s.get(Document, doc_id)
            if doc is None:
                return False
            ids = list(s.scalars(select(Chunk.id).where(Chunk.document_id == doc_id)))
            s.execute(delete(Chunk).where(Chunk.document_id == doc_id))
            s.delete(doc)
            s.commit()
        self.store.delete(ids)
        self.refresh()
        return True

    def get_document(self, doc_id: int) -> dict | None:
        with self.sessions() as s:
            doc = s.get(Document, doc_id)
            if doc is None:
                return None
            chunks = list(
                s.scalars(
                    select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.ord)
                ).all()
            )
        return {
            "id": doc.id,
            "title": doc.title,
            "doc_type": doc.doc_type,
            "filename": doc.filename,
            "char_count": doc.char_count,
            "chunk_count": doc.chunk_count,
            "created_at": doc.created_at.isoformat(),
            "text": "\n\n".join(c.text for c in chunks),
            "chunks": [
                {"id": c.id, "ord": c.ord, "heading": c.heading, "text": c.text} for c in chunks
            ],
        }

    def list_documents(self) -> list[dict]:
        with self.sessions() as s:
            docs = s.scalars(select(Document).order_by(Document.created_at, Document.id)).all()
        return [
            {
                "id": d.id,
                "title": d.title,
                "doc_type": d.doc_type,
                "filename": d.filename,
                "char_count": d.char_count,
                "chunk_count": d.chunk_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ]

    def reset(self) -> None:
        self.store.reset()
        self.refresh()

    # ---- samples ----
    async def seed_samples(self) -> dict:
        existing = {d["title"] for d in self.list_documents()}
        added = 0
        for path in sorted((self.samples_dir / "career").glob("*.md")):
            fm = split_front_matter(path.read_text(encoding="utf-8"))
            title = fm.title or path.stem
            if title in existing:
                continue
            await self.ingest(title, fm.doc_type or "note", fm.text, filename=path.name)
            added += 1
        self._apply_profile()
        docs = self.list_documents()
        return {
            "added": added,
            "documents": len(docs),
            "chunks": sum(d["chunk_count"] for d in docs),
        }

    def _apply_profile(self) -> None:
        path = self.samples_dir / "profile.json"
        if not path.exists():
            return
        profile = json.loads(path.read_text(encoding="utf-8"))
        with self.sessions() as s:
            prefs = s.get(Prefs, 1)
            if prefs is None:
                prefs = Prefs(id=1)
                s.add(prefs)
            if not prefs.name:
                for key in ("name", "tone", "length", "years_experience", "address_gaps", "links"):
                    if key in profile:
                        setattr(prefs, key, profile[key])
            s.commit()

    # ---- search ----
    def chunk_count(self) -> int:
        return len(self._chunks)

    async def search(
        self,
        query: str,
        k: int = 6,
        doc_types: list[str] | None = None,
        exclude_types: list[str] | None = None,
    ) -> list[Hit]:
        if not self._chunks or not query.strip():
            return []

        def allowed(cid: str) -> bool:
            c = self._chunks.get(cid)
            if c is None:
                return False
            if doc_types and c["doc_type"] not in doc_types:
                return False
            return not (exclude_types and c["doc_type"] in exclude_types)

        expanded = self.tax.expand(query)
        bm = [cid for cid, _ in self.bm25.search(expanded, 40) if allowed(cid)][:20]
        qvec = (await self.provider.embed([expanded]))[0]
        vec = [cid for cid, _ in self.store.query(qvec, 40) if allowed(cid)][:20]
        fused = rrf([bm, vec])
        if not fused:
            return []
        candidates = sorted(fused, key=lambda c: -fused[c])
        vectors = self.store.get(candidates)
        chosen = mmr(candidates, fused, vectors, k)
        top = max(fused.values())
        hits = []
        for cid in chosen:
            c = self._chunks[cid]
            hits.append(
                Hit(
                    chunk_id=cid,
                    document_id=c["document_id"],
                    doc_title=c["doc_title"],
                    doc_type=c["doc_type"],
                    heading=c["heading"],
                    text=c["text"],
                    score=round(fused[cid] / top, 4),
                    bm25_rank=bm.index(cid) + 1 if cid in bm else None,
                    vector_rank=vec.index(cid) + 1 if cid in vec else None,
                )
            )
        return hits

    def style_chunks(self, limit: int = 2) -> list[dict]:
        return [c for c in self._chunks.values() if c["doc_type"] == "style_sample"][:limit]

    def entities(self) -> list[str]:
        """Employer/project/institution names harvested from titles and headings."""
        names: set[str] = set()
        raw: list[str] = [d["title"] for d in self.list_documents()]
        for c in self._chunks.values():
            if c["heading"]:
                raw.extend(c["heading"].split(" > "))
        for r in raw:
            r = re.sub(r"\(.*?\)", "", r)
            for part in re.split(r"[,\-–:]", r):
                p = part.strip()
                if len(p) < 4 or p.lower() in GENERIC_HEADINGS:
                    continue
                if not any(w[:1].isupper() for w in p.split()):
                    continue
                names.add(p)
        return sorted(names)


def _main() -> None:  # pragma: no cover - CLI wrapper
    parser = argparse.ArgumentParser(description="CareerForge KB utilities")
    parser.add_argument("--seed", action="store_true", help="load sample career data")
    args = parser.parse_args()
    from app.config import get_settings
    from app.context import build_context

    ctx = build_context(get_settings())
    if args.seed:
        result = asyncio.run(ctx.kb.seed_samples())
        print(
            f"Seeded: {result['added']} added, {result['documents']} documents, {result['chunks']} chunks"
        )
    else:
        docs = ctx.kb.list_documents()
        print(f"{len(docs)} documents, {sum(d['chunk_count'] for d in docs)} chunks")


if __name__ == "__main__":
    _main()
