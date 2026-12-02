"""Server-rendered page shells. Data is loaded client-side from the JSON API."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.agent.state import NODE_ORDER
from app.schemas import (
    APP_STATUSES,
    DOC_TYPE_LABELS,
    DOC_TYPES,
    MODE_LABELS,
    NAV_ITEMS,
    UI_MODE_ORDER,
)

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))
TEMPLATES.env.auto_reload = True
TEMPLATES.env.cache_size = 0
TEMPLATES.env.globals["doc_type_labels"] = DOC_TYPE_LABELS
router = APIRouter()


def _bind_macros() -> None:
    macros = TEMPLATES.env.get_template("macros.html").module
    TEMPLATES.env.globals.update(
        {
            name: getattr(macros, name)
            for name in (
                "page_head",
                "nav_item",
                "stat_card",
                "step_card",
                "doc_type_select",
                "metric",
            )
        }
    )


_bind_macros()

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


def _render(request: Request, name: str, page: str, **extra) -> HTMLResponse:
    _bind_macros()
    return TEMPLATES.TemplateResponse(
        request,
        name,
        {"page": page, "nav": NAV_ITEMS, "doc_type_labels": DOC_TYPE_LABELS, **extra},
    )


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return _render(request, "dashboard.html", "dashboard")


@router.get("/kb", response_class=HTMLResponse)
def kb_page(request: Request):
    return _render(
        request,
        "kb.html",
        "kb",
        doc_types=DOC_TYPES,
        doc_type_labels=DOC_TYPE_LABELS,
    )


@router.get("/kb/{doc_id}", response_class=HTMLResponse)
def kb_detail_page(request: Request, doc_id: int):
    return _render(request, "kb_detail.html", "kb", doc_id=doc_id)


@router.get("/new", response_class=HTMLResponse)
def new_page(request: Request):
    modes = [(m, MODE_LABELS[m]) for m in UI_MODE_ORDER]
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
    return _render(request, "applications.html", "applications", app_statuses=APP_STATUSES)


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
