from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.common import get_ctx
from app.context import AppContext

router = APIRouter()


@router.get("/health")
def health(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"status": "ok", **ctx.settings.public_dict()}
