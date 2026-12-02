from __future__ import annotations

import json
import logging

from app.agent import prompts
from app.agent.deps import RunDeps
from app.agent.state import RunState
from app.schemas import Plan

log = logging.getLogger(__name__)


def fallback_plan(state: RunState) -> Plan:
    reqs = state["jd"]["requirements"]
    queries = [" ".join(r["skill_terms"]) or r["text"] for r in reqs if r["must_have"]] or [
        r["text"] for r in reqs
    ]
    return Plan(
        queries=queries,
        needs_company_research=bool(state.get("company")),
        outline=["opening", "evidence", "closing"],
    )


async def plan(state: RunState, deps: RunDeps) -> dict:
    """Plan retrieval queries; falls back to a deterministic plan on invalid output."""
    try:
        res = await deps.complete(
            task="plan",
            system=prompts.PLAN_SYSTEM,
            user=f"Company: {state.get('company') or 'unknown'}\nRequirements:\n"
            + json.dumps([r["text"] for r in state["jd"]["requirements"]]),
            response_model=Plan,
            temperature=0.0,
            context={"requirements": state["jd"]["requirements"], "company": state.get("company")},
        )
        p = res.parsed
        if not p or not p.queries:
            raise ValueError("empty plan")
        p.needs_company_research = p.needs_company_research and bool(state.get("company"))
    except Exception as exc:  # deterministic fallback keeps the run going
        log.warning("plan fallback: %s", exc.__class__.__name__)
        p = fallback_plan(state)
    return {"plan": p.model_dump(), "_summary": f"{len(p.queries)} queries"}
