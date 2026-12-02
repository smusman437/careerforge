from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.common import ApiError, get_ctx
from app.context import AppContext
from app.models import Application, Run
from app.schemas import ApplicationIn, ApplicationPatch

router = APIRouter()


def _dump(a: Application) -> dict:
    return {
        "id": a.id,
        "title": a.title,
        "company": a.company,
        "status": a.status,
        "run_id": a.run_id,
        "url": a.url,
        "notes": a.notes,
        "follow_up_date": a.follow_up_date,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


@router.get("/applications")
def list_apps(ctx: AppContext = Depends(get_ctx)) -> list[dict]:
    with ctx.sessions() as s:
        return [
            _dump(a)
            for a in s.scalars(select(Application).order_by(Application.created_at.desc())).all()
        ]


@router.post("/applications", status_code=201)
def create_app(body: ApplicationIn, ctx: AppContext = Depends(get_ctx)) -> dict:
    with ctx.sessions() as s:
        url = body.url
        if body.run_id:
            run = s.get(Run, body.run_id)
            if run is None:
                raise ApiError(404, "not_found", "Run not found.")
            url = url or run.job_url
        a = Application(
            title=body.title.strip(),
            company=body.company.strip(),
            run_id=body.run_id,
            url=url,
            notes=body.notes or "",
        )
        s.add(a)
        s.commit()
        return _dump(a)


@router.patch("/applications/{app_id}")
def update_app(app_id: int, body: ApplicationPatch, ctx: AppContext = Depends(get_ctx)) -> dict:
    with ctx.sessions() as s:
        a = s.get(Application, app_id)
        if a is None:
            raise ApiError(404, "not_found", "Application not found.")
        for k, v in body.model_dump(exclude_unset=True).items():
            if k == "follow_up_date" and v == "":
                v = None
            setattr(a, k, v)
        s.commit()
        return _dump(a)


@router.delete("/applications/{app_id}")
def delete_app(app_id: int, ctx: AppContext = Depends(get_ctx)) -> dict:
    with ctx.sessions() as s:
        a = s.get(Application, app_id)
        if a is None:
            raise ApiError(404, "not_found", "Application not found.")
        s.delete(a)
        s.commit()
    return {"deleted": app_id}
