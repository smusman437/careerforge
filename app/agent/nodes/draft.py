from __future__ import annotations

from app.agent import prompts
from app.agent.deps import RunDeps
from app.agent.state import RunState


def llm_context(state: RunState, deps: RunDeps) -> dict:
    """Structured context for the mock provider (real providers use the prompt text)."""
    return {
        "mode": state["mode"],
        "prefs": state.get("prefs", {}),
        "company": state.get("company"),
        "role": state.get("role"),
        "evidence": state.get("evidence", []),
        "coverage": state.get("coverage", []),
        "scenario": deps.scenario,
    }


async def draft(state: RunState, deps: RunDeps) -> dict:
    """Stream the deliverable from evidence only."""
    prefs = state.get("prefs", {})
    parts: list[str] = []
    async for tok in deps.stream(
        task="draft",
        system=prompts.drafter_system(state["mode"], prefs, bool(prefs.get("address_gaps"))),
        user=prompts.drafter_user(
            dict(state), deps.style_notes, deps.options.get("extra_instructions") or ""
        ),
        temperature=0.4,
        context=llm_context(state, deps),
    ):
        parts.append(tok)
        deps.emit("token", "draft", {"target": "draft", "text": tok})
    text = "".join(parts)
    return {"draft": text, "_summary": f"{len(text.split())} words"}
