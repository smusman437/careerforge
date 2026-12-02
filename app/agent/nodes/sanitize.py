from __future__ import annotations

from app.agent.deps import RunDeps
from app.agent.guardrails import neutralize
from app.agent.state import RunState


async def sanitize(state: RunState, deps: RunDeps) -> dict:
    """Neutralize suspected prompt injections and cap the job post length."""
    clean, flags = neutralize(state.get("job_text_raw", ""))
    if flags:
        deps.emit("injection", "sanitize", {"flags": flags})
    return {
        "job_text": clean,
        "injection_flags": flags,
        "_summary": f"{len(flags)} injection flag(s)",
    }
