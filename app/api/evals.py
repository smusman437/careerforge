from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.common import ApiError, get_ctx
from app.context import AppContext

router = APIRouter()


@router.post("/evals/run")
async def run_evals(ctx: AppContext = Depends(get_ctx)) -> dict:
    from evals.runner import run_golden

    report = await run_golden(ctx.settings, write_files=True)
    ctx.latest_eval = report
    return report


@router.get("/evals/latest")
def latest(ctx: AppContext = Depends(get_ctx)) -> dict:
    if ctx.latest_eval is None:
        from evals.runner import load_latest

        ctx.latest_eval = load_latest()
    if ctx.latest_eval is None:
        raise ApiError(404, "not_found", "No eval report yet. Run the evals first.")
    return ctx.latest_eval
