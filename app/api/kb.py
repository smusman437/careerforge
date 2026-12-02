from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.api.common import ApiError, get_ctx
from app.context import AppContext
from app.kb.parsing import EmptyText, UnsupportedFile, parse_file, sanitize_filename
from app.schemas import FactIn, TextDocIn, normalize_doc_type

router = APIRouter()

BLOCKED_MIME_PREFIXES = (
    "application/x-msdownload",
    "application/x-executable",
    "application/x-dosexec",
    "application/x-sh",
    "text/html",
    "image/",
    "video/",
    "audio/",
)


@router.post("/kb/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form("note"),
    title: str | None = Form(None),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    try:
        doc_type = normalize_doc_type(doc_type)
    except ValueError as exc:
        raise ApiError(422, "invalid_doc_type", str(exc)) from exc
    filename = sanitize_filename(file.filename or "upload")
    mime = (file.content_type or "").lower()
    if mime.startswith(BLOCKED_MIME_PREFIXES):
        raise ApiError(
            415, "unsupported_type", f"Unsupported file type '{mime}'. Use PDF, DOCX, MD, or TXT."
        )
    limit = ctx.settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "too_large", f"File is larger than {ctx.settings.max_upload_mb} MB.")
    try:
        parsed = parse_file(filename, data)
    except UnsupportedFile as exc:
        raise ApiError(415, "unsupported_type", str(exc)) from exc
    except EmptyText as exc:
        raise ApiError(422, "empty_text", str(exc)) from exc
    doc = await ctx.kb.ingest(
        (title or "").strip() or parsed.title or Path(filename).stem,
        doc_type if doc_type != "note" or not parsed.doc_type else parsed.doc_type,
        parsed.text,
        filename=filename,
    )
    return {
        "id": doc.id,
        "title": doc.title,
        "doc_type": doc.doc_type,
        "chunk_count": doc.chunk_count,
    }


@router.post("/kb/text", status_code=201)
async def add_text(body: TextDocIn, ctx: AppContext = Depends(get_ctx)) -> dict:
    if not body.text.strip():
        raise ApiError(422, "empty_text", "Text is empty.")
    doc = await ctx.kb.ingest(body.title, body.doc_type, body.text)
    return {
        "id": doc.id,
        "title": doc.title,
        "doc_type": doc.doc_type,
        "chunk_count": doc.chunk_count,
    }


@router.get("/kb/documents")
def list_documents(ctx: AppContext = Depends(get_ctx)) -> list[dict]:
    return ctx.kb.list_documents()


@router.get("/kb/documents/{doc_id}")
def get_document(doc_id: int, ctx: AppContext = Depends(get_ctx)) -> dict:
    doc = ctx.kb.get_document(doc_id)
    if doc is None:
        raise ApiError.not_found("Document")
    return doc


@router.delete("/kb/documents/{doc_id}")
def delete_document(doc_id: int, ctx: AppContext = Depends(get_ctx)) -> dict:
    if not ctx.kb.delete(doc_id):
        raise ApiError.not_found("Document")
    return {"deleted": doc_id}


@router.get("/kb/search")
async def search(
    q: str = Query("", max_length=500),
    k: int = Query(6, ge=1, le=20),
    ctx: AppContext = Depends(get_ctx),
) -> list[dict]:
    hits = await ctx.kb.search(q, k=k)
    return [h.to_dict() for h in hits]


@router.post("/kb/facts", status_code=201)
async def add_fact(body: FactIn, ctx: AppContext = Depends(get_ctx)) -> dict:
    skill = body.skill.strip()
    doc = await ctx.kb.ingest(f"Confirmed fact: {skill}", "fact", body.text.strip())
    return {"id": doc.id, "title": doc.title, "doc_type": "fact", "chunk_count": doc.chunk_count}


@router.post("/kb/seed-samples")
async def seed_samples(ctx: AppContext = Depends(get_ctx)) -> dict:
    return await ctx.kb.seed_samples()


_NAME_RE = re.compile(r"^[a-z0-9_\-]{1,80}$")


def _jd_title(text: str, name: str) -> str:
    for line in text.splitlines()[:5]:
        m = re.match(r"^\s*(?:Job Title|Title|Role):\s*(.+)$", line, re.I)
        if m:
            return m.group(1).strip()
    return name


@router.get("/samples/jds")
def sample_jds(ctx: AppContext = Depends(get_ctx)) -> list[dict]:
    folder = Path(ctx.settings.samples_dir) / "jds"
    return [
        {"name": p.stem, "title": _jd_title(p.read_text(encoding="utf-8"), p.stem)}
        for p in sorted(folder.glob("*.md"))
    ]


@router.get("/samples/jds/{name}")
def sample_jd(name: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    if not _NAME_RE.match(name):
        raise ApiError.not_found("Sample")
    path = Path(ctx.settings.samples_dir) / "jds" / f"{name}.md"
    if not path.exists():
        raise ApiError.not_found("Sample")
    return {"name": name, "text": path.read_text(encoding="utf-8")}
