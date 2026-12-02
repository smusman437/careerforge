"""Test-only endpoints. The router is mounted only when APP_ENV=test."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import delete

from app.api.common import get_ctx
from app.context import AppContext, ensure_prefs
from app.models import Application, Artifact, Chunk, Document, Feedback, Prefs, Run, RunEvent

router = APIRouter()


@router.post("/test/reset")
async def reset(ctx: AppContext = Depends(get_ctx)) -> dict:
    await ctx.runner.wait_all()
    with ctx.sessions() as s:
        for model in (Feedback, Application, Artifact, RunEvent, Run, Chunk, Document, Prefs):
            s.execute(delete(model))
        s.commit()
    ctx.kb.reset()
    ctx.bus.reset()
    ctx.rate_limiter.reset()
    ctx.latest_eval = None
    ensure_prefs(ctx.sessions)
    return {"reset": True}
