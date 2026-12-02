from __future__ import annotations

from app.agent import prompts
from app.agent.deps import RunDeps
from app.agent.nodes.draft import llm_context
from app.agent.state import RunState


async def revise(state: RunState, deps: RunDeps) -> dict:
    """Rewrite the draft using verifier feedback."""
    prefs = state.get("prefs", {})
    report = state.get("verification") or {}
    ctx = llm_context(state, deps) | {"draft": state.get("draft", ""), "report": report}
    parts: list[str] = []
    async for tok in deps.stream(
        task="revise",
        system=prompts.revise_system(state["mode"], prefs, bool(prefs.get("address_gaps"))),
        user=prompts.revise_user(
            dict(state), report, deps.style_notes, deps.options.get("extra_instructions") or ""
        ),
        temperature=0.2,
        context=ctx,
    ):
        parts.append(tok)
        deps.emit("token", "revise", {"target": "revise", "text": tok})
    revisions = state.get("revisions", 0) + 1
    return {"draft": "".join(parts), "revisions": revisions, "_summary": f"revision {revisions}"}
