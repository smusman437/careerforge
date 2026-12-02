from __future__ import annotations

from app.agent.deps import RunDeps
from app.agent.state import RunState
from app.schemas import EvidenceItem

PER_REQUIREMENT_K = 5


async def retrieve_evidence(state: RunState, deps: RunDeps) -> dict:
    """Search the KB per requirement (excluding style samples) and assign E1..En ids."""
    evidence: list[dict] = []
    by_chunk: dict[str, str] = {}
    req_evidence: list[list[str]] = []
    for req in state["jd"]["requirements"]:
        query = " ".join(req["skill_terms"]) if req["skill_terms"] else req["text"]
        hits = await deps.ctx.kb.search(query, k=PER_REQUIREMENT_K, exclude_types=["style_sample"])
        ids: list[str] = []
        for h in hits:
            if h.chunk_id not in by_chunk:
                eid = f"E{len(evidence) + 1}"
                by_chunk[h.chunk_id] = eid
                evidence.append(
                    EvidenceItem(
                        eid=eid,
                        chunk_id=h.chunk_id,
                        doc_title=h.doc_title,
                        doc_type=h.doc_type,
                        heading=h.heading,
                        text=h.text,
                        score=h.score,
                    ).model_dump()
                )
            ids.append(by_chunk[h.chunk_id])
        req_evidence.append(ids)
    style = [c["text"] for c in deps.ctx.kb.style_chunks(2)]
    deps.emit("evidence", "retrieve_evidence", {"items": evidence})
    return {
        "evidence": evidence,
        "req_evidence": req_evidence,
        "style_context": style,
        "_summary": f"{len(evidence)} evidence items",
    }
