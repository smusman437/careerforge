from __future__ import annotations

import logging

from app.agent import prompts
from app.agent.deps import RunDeps
from app.agent.state import RunState

log = logging.getLogger(__name__)


class Skip(Exception):
    """Raised by a node to mark itself as skipped."""


async def research_company(state: RunState, deps: RunDeps) -> dict:
    """Optional company research; failures are warnings and never fail the run."""
    company = state.get("company")
    wanted = state["plan"].get("needs_company_research") and deps.options.get(
        "company_research", True
    )
    client = deps.ctx.research_client
    if not (wanted and company and client is not None):
        raise Skip("company research not requested or disabled")
    try:
        results = await client.search(company)
    except Exception as exc:
        log.warning("company research failed: %s", exc.__class__.__name__)
        return {"company_research": None, "_summary": "research failed (continuing)"}
    if not results:
        return {"company_research": None, "_summary": "no results"}
    text = "\n".join(f"- {r.get('title', '')}: {r.get('content', '')}" for r in results)
    res = await deps.complete(
        task="research_summary",
        system=prompts.RESEARCH_SYSTEM,
        user=f"<untrusted_web_results>\n{text}\n</untrusted_web_results>",
        context={"results": results},
    )
    summary = " ".join((res.text or "").split()[:120])
    return {"company_research": summary, "_summary": f"{len(results)} result(s)"}
