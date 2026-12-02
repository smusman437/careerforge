"""Claim-level verification (spec 9.6)."""

from __future__ import annotations

import asyncio

from app.agent.claims import (
    _remove_phrases,
    claim_body,
    evidence_ids,
    has_gap_tag,
    has_learning_phrase,
    is_fact_bearing,
    mentions_terms,
    split_sentences,
)
from app.agent.deps import RunDeps
from app.agent.state import RunState
from app.kb.taxonomy import Taxonomy
from app.schemas import ClaimCheck, VerificationReport
from app.textutil import numbers


def ignore_phrases(state: RunState) -> list[str]:
    jd = state.get("jd") or {}
    return [
        p
        for p in (
            state.get("company"),
            state.get("role"),
            jd.get("role_title"),
            jd.get("company"),
            (state.get("prefs") or {}).get("name"),
        )
        if p
    ]


def deterministic_check(
    sentence: str,
    evidence: dict[str, dict],
    missing: set[str],
    kb_terms: set[str],
    tax: Taxonomy,
    entities: list[str],
    ignore: list[str],
) -> ClaimCheck | None:
    """Return a failing/terminal ClaimCheck, a pending one (status 'supported', needs judge), or None if not a claim."""
    eids = evidence_ids(sentence)
    gap = has_gap_tag(sentence)
    if not (eids or gap or is_fact_bearing(sentence, tax, entities, ignore)):
        return None
    if claim_body(sentence).endswith("?"):
        return None
    if gap:
        if not has_learning_phrase(sentence):
            return ClaimCheck(
                sentence=sentence,
                evidence_ids=eids,
                status="unsupported",
                reason="[GAP] sentence must state learning intent",
            )
        return ClaimCheck(
            sentence=sentence, evidence_ids=eids, status="supported", reason="honest gap statement"
        )
    if not eids:
        return ClaimCheck(
            sentence=sentence,
            evidence_ids=[],
            status="untagged",
            reason="fact-bearing sentence without evidence tag",
        )
    unknown = [e for e in eids if e not in evidence]
    if unknown:
        return ClaimCheck(
            sentence=sentence,
            evidence_ids=eids,
            status="unsupported",
            reason=f"unknown evidence id(s): {', '.join(unknown)}",
        )
    ev_text = "\n".join(f"{evidence[e].get('heading') or ''}\n{evidence[e]['text']}" for e in eids)
    body = _remove_phrases(claim_body(sentence), ignore)
    bad_nums = numbers(body) - numbers(ev_text)
    if bad_nums:
        return ClaimCheck(
            sentence=sentence,
            evidence_ids=eids,
            status="unsupported",
            reason=f"number(s) not in cited evidence: {', '.join(sorted(bad_nums))}",
        )
    hit_missing = mentions_terms(sentence, missing, tax, ignore)
    if hit_missing:
        return ClaimCheck(
            sentence=sentence,
            evidence_ids=eids,
            status="unsupported",
            reason=f"claims missing skill(s): {', '.join(sorted(hit_missing))}",
        )
    unknown_skills = tax.extract_terms(body) - kb_terms
    if unknown_skills:
        return ClaimCheck(
            sentence=sentence,
            evidence_ids=eids,
            status="unsupported",
            reason=f"skill(s) not in knowledge base: {', '.join(sorted(unknown_skills))}",
        )
    return ClaimCheck(sentence=sentence, evidence_ids=eids, status="supported", reason="pending")


async def build_report(state: RunState, deps: RunDeps, text: str) -> VerificationReport:
    evidence = {e["eid"]: e for e in state.get("evidence", [])}
    missing = {
        t
        for c in state.get("coverage", [])
        if c["status"] == "missing"
        for t in c["requirement"]["skill_terms"]
    }
    kb_terms: set[str] = set()
    for c in deps.ctx.kb._chunks.values():
        kb_terms |= deps.tax.extract_terms(c["text"])
    entities = deps.ctx.kb.entities()
    ignore = ignore_phrases(state)
    checks: list[ClaimCheck] = []
    pending: list[tuple[int, str, str]] = []
    for s in split_sentences(text):
        chk = deterministic_check(s, evidence, missing, kb_terms, deps.tax, entities, ignore)
        if chk is None:
            continue
        if chk.status == "supported" and chk.reason == "pending":
            ev_text = "\n".join(
                f"{evidence[e].get('heading') or ''}\n{evidence[e]['text']}"
                for e in chk.evidence_ids
            )
            pending.append((len(checks), claim_body(s), ev_text))
        checks.append(chk)
    verdicts = await asyncio.gather(*(deps.judge(claim, ev) for _, claim, ev in pending))
    for (idx, _, _), v in zip(pending, verdicts, strict=True):
        checks[idx].status = v.status
        checks[idx].reason = v.reason
    unsupported = sum(1 for c in checks if c.status == "unsupported")
    untagged = sum(1 for c in checks if c.status == "untagged")
    partial = sum(1 for c in checks if c.status == "partial")
    return VerificationReport(
        verdict="pass" if unsupported == 0 and untagged == 0 else "fail",
        claims=checks,
        unsupported=unsupported,
        untagged=untagged,
        partial=partial,
    )


async def verify(state: RunState, deps: RunDeps) -> dict:
    report = await build_report(state, deps, state.get("draft", ""))
    attempt = state.get("revisions", 0) + 1
    deps.emit("verification", "verify", {"report": report.model_dump(), "attempt": attempt})
    return {
        "verification": report.model_dump(),
        "_summary": f"{report.verdict}: {report.unsupported} unsupported, {report.untagged} untagged",
    }
