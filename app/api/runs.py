from __future__ import annotations

import asyncio
from collections import Counter

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select

from app.agent.events import TERMINAL, format_sse
from app.agent.guardrails import MAX_JD_CHARS
from app.agent.state import NODE_ORDER
from app.api.common import ApiError, get_ctx
from app.context import AppContext
from app.export.docx_export import to_docx
from app.export.md_export import to_markdown
from app.export.pdf_export import to_pdf
from app.models import Artifact, Feedback, Run
from app.schemas import FeedbackIn, RunIn
from app.textutil import slugify

router = APIRouter()


def _run_summary(r: Run) -> dict:
    return {
        "id": r.id,
        "mode": r.mode,
        "status": r.status,
        "job_title": r.job_title,
        "company": r.company,
        "match_score": r.match_score,
        "verification_status": r.verification_status,
        "revisions": r.revisions,
        "provider": r.provider,
        "created_at": r.created_at.isoformat(),
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


def _get_run(ctx: AppContext, run_id: str) -> Run:
    with ctx.sessions() as s:
        run = s.get(Run, run_id)
    if run is None:
        raise ApiError(404, "not_found", "Run not found.")
    return run


def _latest_artifact(ctx: AppContext, run_id: str) -> Artifact | None:
    with ctx.sessions() as s:
        return s.scalars(
            select(Artifact).where(Artifact.run_id == run_id).order_by(Artifact.id.desc())
        ).first()


@router.post("/runs", status_code=201)
async def create_run(body: RunIn, request: Request, ctx: AppContext = Depends(get_ctx)) -> dict:
    text = body.job_text.strip()
    if not text:
        raise ApiError(422, "empty_job_text", "Paste a job description first.")
    if len(text) > MAX_JD_CHARS:
        raise ApiError(
            422, "job_text_too_long", f"Job description is longer than {MAX_JD_CHARS} characters."
        )
    ip = request.client.host if request.client else "unknown"
    if not ctx.rate_limiter.allow(ip):
        raise ApiError(429, "rate_limited", "Too many runs this hour. Please wait and try again.")
    run_id = ctx.runner.create_run(
        job_text=text,
        mode=body.mode,
        company=(body.company or "").strip() or None,
        role=(body.role or "").strip() or None,
        job_url=body.job_url,
        options=body.options.model_dump(),
    )
    ctx.runner.start(run_id)
    return {"run_id": run_id}


@router.get("/runs")
def list_runs(
    limit: int = Query(20, ge=1, le=200), ctx: AppContext = Depends(get_ctx)
) -> list[dict]:
    with ctx.sessions() as s:
        runs = s.scalars(select(Run).order_by(Run.created_at.desc()).limit(limit)).all()
    return [_run_summary(r) for r in runs]


@router.get("/runs/{run_id}")
def get_run(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    run = _get_run(ctx, run_id)
    events = [e for e in ctx.bus.history(run_id) if e["type"] != "token"]
    coverage, missing, evidence, verifications = [], [], [], []
    for e in events:
        if e["type"] == "requirements":
            coverage, missing = e["payload"]["coverage"], e["payload"]["missing"]
        elif e["type"] == "evidence":
            evidence = e["payload"]["items"]
        elif e["type"] == "verification":
            verifications.append(
                {"attempt": e["payload"]["attempt"], "report": e["payload"]["report"]}
            )
    art = _latest_artifact(ctx, run_id)
    return {
        **_run_summary(run),
        "job_url": run.job_url,
        "error": run.error,
        "injection_flags": run.injection_flags or [],
        "tokens_in": run.tokens_in,
        "tokens_out": run.tokens_out,
        "cost_usd": run.cost_usd,
        "coverage": coverage,
        "missing": missing,
        "evidence": evidence,
        "verifications": verifications,
        "verification": verifications[-1]["report"] if verifications else None,
        "artifact": (
            {
                "kind": art.kind,
                "content_clean": art.content_clean,
                "html_clean": art.html_clean,
                "html_cited": art.html_cited,
            }
            if art
            else None
        ),
    }


@router.get("/runs/{run_id}/events")
async def run_events(
    run_id: str,
    request: Request,
    last_event_id: int | None = Query(None, alias="lastEventId"),
    ctx: AppContext = Depends(get_ctx),
):
    _get_run(ctx, run_id)
    header = request.headers.get("last-event-id")
    after = int(header) if header and header.isdigit() else (last_event_id or 0)

    async def gen():
        last = after
        q = ctx.bus.subscribe(run_id)
        try:
            for e in ctx.bus.history(run_id, last):
                yield format_sse(e)
                last = e["seq"]
                if e["type"] in TERMINAL:
                    return
            if _get_run(ctx, run_id).status in ("succeeded", "failed"):
                return
            while True:
                try:
                    e = await asyncio.wait_for(q.get(), timeout=10)
                except TimeoutError:
                    if await request.is_disconnected():
                        return
                    yield ": keepalive\n\n"
                    continue
                if e["seq"] <= last:
                    continue
                last = e["seq"]
                yield format_sse(e)
                if e["type"] in TERMINAL:
                    return
        finally:
            ctx.bus.unsubscribe(run_id, q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/runs/{run_id}/trace")
def run_trace(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    run = _get_run(ctx, run_id)
    all_events = ctx.bus.history(run_id)
    tokens = Counter(e["node"] for e in all_events if e["type"] == "token")
    events = [e for e in all_events if e["type"] != "token"]
    nodes: dict[str, dict] = {}
    for e in events:
        node = e["node"]
        if not node:
            continue
        info = nodes.setdefault(
            node,
            {
                "node": node,
                "runs": 0,
                "duration_ms": 0,
                "state": "pending",
                "tokens_in": 0,
                "tokens_out": 0,
                "summary": "",
            },
        )
        if e["type"] == "step_finished":
            info["runs"] += 1
            info["duration_ms"] += int(e["payload"].get("duration_ms", 0))
            info["tokens_in"] += int(e["payload"].get("tokens_in", 0))
            info["tokens_out"] += int(e["payload"].get("tokens_out", 0))
            info["summary"] = e["payload"].get("summary", "")
            info["state"] = "done"
        elif e["type"] == "step_skipped" and info["state"] == "pending":
            info["state"] = "skipped"
        elif e["type"] == "run_failed":
            info["state"] = "failed"
    ordered = [nodes[n] for n in NODE_ORDER if n in nodes]
    total_ms = None
    if run.finished_at and run.created_at:
        total_ms = int(
            (
                run.finished_at.replace(tzinfo=None) - run.created_at.replace(tzinfo=None)
            ).total_seconds()
            * 1000
        )
    return {
        "run_id": run_id,
        "provider": run.provider,
        "status": run.status,
        "mode": run.mode,
        "total_duration_ms": total_ms,
        "node_duration_ms": sum(n["duration_ms"] for n in ordered),
        "nodes": ordered,
        "tokens_in": run.tokens_in,
        "tokens_out": run.tokens_out,
        "cost_usd": run.cost_usd,
        "revisions": run.revisions,
        "verification_status": run.verification_status,
        "injection_flags": run.injection_flags or [],
        "token_events": dict(tokens),
        "events": events,
    }


@router.post("/runs/{run_id}/rerun", status_code=201)
async def rerun(run_id: str, request: Request, ctx: AppContext = Depends(get_ctx)) -> dict:
    run = _get_run(ctx, run_id)
    ip = request.client.host if request.client else "unknown"
    if not ctx.rate_limiter.allow(ip):
        raise ApiError(429, "rate_limited", "Too many runs this hour. Please wait and try again.")
    new_id = ctx.runner.create_run(
        job_text=run.job_text,
        mode=run.mode,
        company=run.company,
        role=run.job_title,
        job_url=run.job_url,
        options=dict(run.options or {}),
    )
    ctx.runner.start(new_id)
    return {"run_id": new_id}


@router.post("/runs/{run_id}/feedback", status_code=201)
def feedback(run_id: str, body: FeedbackIn, ctx: AppContext = Depends(get_ctx)) -> dict:
    _get_run(ctx, run_id)
    with ctx.sessions() as s:
        fb = Feedback(
            run_id=run_id, rating=body.rating, comment=(body.comment or "").strip()[:2000]
        )
        s.add(fb)
        s.commit()
        return {"id": fb.id, "rating": fb.rating}


MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "md": "text/markdown; charset=utf-8",
}


@router.get("/runs/{run_id}/export")
def export(
    run_id: str,
    format: str = Query("md", pattern="^(docx|pdf|md)$"),
    variant: str = Query("clean", pattern="^(clean|cited)$"),
    ctx: AppContext = Depends(get_ctx),
) -> Response:
    run = _get_run(ctx, run_id)
    art = _latest_artifact(ctx, run_id)
    if art is None:
        raise ApiError(409, "not_ready", "This run has no output yet.")
    text = art.content_clean if variant == "clean" else art.content_cited
    title = f"{run.job_title or 'Application'} - {run.company or ''}".strip(" -")
    if format == "docx":
        data = to_docx(text, title)
    elif format == "pdf":
        data = to_pdf(text, title)
    else:
        data = to_markdown(text)
    name = f"careerforge-{slugify(run.company or 'application')}-{run.mode.replace('_', '-')}"
    if variant == "cited":
        name += "-cited"
    return Response(
        content=data,
        media_type=MEDIA[format],
        headers={"Content-Disposition": f'attachment; filename="{name}.{format}"'},
    )
