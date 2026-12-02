from __future__ import annotations

from app.agent import prompts
from app.agent.deps import RunDeps
from app.agent.guardrails import wrap_untrusted
from app.agent.state import RunState
from app.schemas import JDAnalysis, Requirement


def normalize_requirements(jd: JDAnalysis, deps: RunDeps) -> JDAnalysis:
    """Map skill terms onto the taxonomy; requirements with no known terms become `other`."""
    reqs: list[Requirement] = []
    for r in jd.requirements:
        terms: list[str] = []
        for t in r.skill_terms:
            n = deps.tax.normalize(t)
            if n and n not in terms:
                terms.append(n)
        if not terms and r.kind == "skill":
            terms = [t for t in deps.tax.ordered_terms(r.text)]
        kind = r.kind if (terms or r.kind != "skill") else "other"
        reqs.append(Requirement(text=r.text, kind=kind, must_have=r.must_have, skill_terms=terms))
    jd.requirements = reqs
    jd.ats_keywords = [
        n for n in (deps.tax.normalize(k) for k in jd.ats_keywords) if n
    ] or jd.ats_keywords
    return jd


async def analyze_jd(state: RunState, deps: RunDeps) -> dict:
    """Extract a structured JDAnalysis from the sanitized job post."""
    hints = f"Company hint: {state.get('company') or 'none'}\nRole hint: {state.get('role') or 'none'}\n"
    res = await deps.complete(
        task="analyze_jd",
        system=prompts.ANALYZE_SYSTEM,
        user=hints + wrap_untrusted(state["job_text"]),
        response_model=JDAnalysis,
        temperature=0.0,
        context={
            "job_text": state["job_text"],
            "company": state.get("company"),
            "role": state.get("role"),
        },
    )
    jd = normalize_requirements(res.parsed, deps)
    company = state.get("company") or jd.company
    role = state.get("role") or jd.role_title
    n = len(jd.requirements)
    return {
        "jd": jd.model_dump(),
        "company": company,
        "role": role,
        "_summary": f"{role}: {n} requirements",
    }
