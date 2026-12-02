from __future__ import annotations

from app.agent.deps import RunDeps
from app.agent.scoring import match_score, requirement_status
from app.agent.state import RunState
from app.schemas import EvidenceItem, Requirement, RequirementCoverage


async def gap_analysis(state: RunState, deps: RunDeps) -> dict:
    """Compute per-requirement coverage, missing skills, and the match score."""
    ev = {e["eid"]: EvidenceItem(**e) for e in state.get("evidence", [])}
    years = int(state.get("prefs", {}).get("years_experience") or 0)
    coverage: list[RequirementCoverage] = []
    for req_d, eids in zip(
        state["jd"]["requirements"], state.get("req_evidence", []), strict=False
    ):
        req = Requirement(**req_d)
        hits = [ev[e] for e in eids if e in ev]
        status = requirement_status(req, hits, deps.tax, years)
        concrete = [
            e
            for e in eids
            if req.skill_terms and set(req.skill_terms) & deps.tax.extract_terms(ev[e].text)
        ]
        coverage.append(
            RequirementCoverage(requirement=req, status=status, evidence_ids=concrete or eids[:2])
        )
    score = match_score(coverage)
    missing: list[str] = []
    for c in coverage:
        if c.status == "missing":
            missing.extend(t for t in c.requirement.skill_terms if t not in missing)
    cov = [c.model_dump() for c in coverage]
    deps.emit(
        "requirements", "gap_analysis", {"coverage": cov, "missing": missing, "match_score": score}
    )
    return {
        "coverage": cov,
        "match_score": score,
        "_summary": f"score {score}, {len(missing)} missing",
    }
