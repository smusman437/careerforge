"""Server-rendered page shells. Data is loaded client-side from the JSON API."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.agent.state import NODE_ORDER
from app.schemas import DOC_TYPES, MODES

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))
router = APIRouter()

NODE_LABELS = {
    "sanitize": "Sanitize input",
    "analyze_jd": "Analyze job post",
    "plan": "Plan",
    "retrieve_evidence": "Retrieve evidence",
    "research_company": "Company research",
    "gap_analysis": "Gap analysis",
    "draft": "Draft",
    "verify": "Verify claims",
    "revise": "Revise",
    "finalize": "Finalize",
}
MODE_LABELS = {
    "cover_letter": "Cover letter",
    "tailored_cv": "Tailored CV",
    "proposal": "Freelance proposal",
    "recruiter_message": "Recruiter message",
    "interview_prep": "Interview prep",
    "gap_analysis": "Gap analysis only",
}


def _render(request: Request, name: str, page: str, **extra) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, name, {"page": page, **extra})


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return _render(request, "dashboard.html", "dashboard")


@router.get("/kb", response_class=HTMLResponse)
def kb_page(request: Request):
    return _render(request, "kb.html", "kb", doc_types=DOC_TYPES)


@router.get("/new", response_class=HTMLResponse)
def new_page(request: Request):
    modes = [
        (m, MODE_LABELS[m])
        for m in (
            "cover_letter",
            "tailored_cv",
            "proposal",
            "recruiter_message",
            "interview_prep",
            "gap_analysis",
        )
        if m in MODES
    ]
    return _render(request, "new.html", "new", modes=modes)


@router.get("/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: str):
    return _render(
        request, "run.html", "run", run_id=run_id, nodes=[(n, NODE_LABELS[n]) for n in NODE_ORDER]
    )


@router.get("/runs/{run_id}/trace", response_class=HTMLResponse)
def trace_page(request: Request, run_id: str):
    return _render(request, "trace.html", "trace", run_id=run_id)


@router.get("/applications", response_class=HTMLResponse)
def applications_page(request: Request):
    return _render(request, "applications.html", "applications")


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return _render(request, "settings.html", "settings")


@router.get("/evals", response_class=HTMLResponse)
def evals_page(request: Request):
    return _render(request, "evals.html", "evals")


def not_found(request: Request) -> HTMLResponse:
    resp = _render(request, "base.html", "notfound")
    resp.status_code = 404
    return resp
