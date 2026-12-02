from __future__ import annotations

from fastapi import APIRouter, Depends

from app.agent.runner import load_prefs
from app.api.common import get_ctx
from app.context import AppContext
from app.models import Prefs
from app.schemas import PrefsIn

router = APIRouter()


@router.get("/prefs")
def get_prefs(ctx: AppContext = Depends(get_ctx)) -> dict:
    return load_prefs(ctx)


@router.put("/prefs")
def put_prefs(body: PrefsIn, ctx: AppContext = Depends(get_ctx)) -> dict:
    with ctx.sessions() as s:
        p = s.get(Prefs, 1) or Prefs(id=1)
        for k, v in body.model_dump().items():
            setattr(p, k, v)
        s.add(p)
        s.commit()
    return load_prefs(ctx)
