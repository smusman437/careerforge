"""Parse uploaded files (PDF/DOCX/MD/TXT) into text, with optional front matter."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import yaml

ALLOWED_EXT = {".pdf", ".docx", ".md", ".markdown", ".txt"}


class UnsupportedFile(ValueError):
    pass


class EmptyText(ValueError):
    pass


@dataclass
class Parsed:
    text: str
    title: str | None = None
    doc_type: str | None = None


_FRONT_RE = re.compile(r"^\ufeff?---\s*\n(.*?)\n---\s*\n", re.S)


def sanitize_filename(name: str) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")
    return base[:120] or "upload"


def split_front_matter(text: str) -> Parsed:
    m = _FRONT_RE.match(text)
    if not m:
        return Parsed(text=text)
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    return Parsed(
        text=text[m.end() :],
        title=str(meta["title"]) if meta.get("title") else None,
        doc_type=str(meta["doc_type"]) if meta.get("doc_type") else None,
    )


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((p.extract_text() or "") for p in reader.pages)


def _docx(data: bytes) -> str:
    import docx

    d = docx.Document(io.BytesIO(data))
    lines = []
    for p in d.paragraphs:
        style = (p.style.name or "").lower() if p.style is not None else ""
        txt = p.text.strip()
        if not txt:
            continue
        if style.startswith("heading"):
            level = re.findall(r"\d", style)
            lines.append("#" * int(level[0] if level else 1) + " " + txt)
        elif "list" in style:
            lines.append("- " + txt)
        else:
            lines.append(txt)
    return "\n\n".join(lines)


def parse_file(filename: str, data: bytes) -> Parsed:
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_EXT:
        raise UnsupportedFile(
            f"Unsupported file type '{ext or 'none'}'. Use PDF, DOCX, MD, or TXT."
        )
    try:
        if ext == ".pdf":
            parsed = Parsed(text=_pdf(data))
        elif ext == ".docx":
            parsed = Parsed(text=_docx(data))
        else:
            parsed = split_front_matter(data.decode("utf-8", errors="replace"))
    except UnsupportedFile:
        raise
    except Exception as exc:
        raise EmptyText(f"Could not read this file: {exc.__class__.__name__}.") from exc
    parsed.text = parsed.text.replace("\r\n", "\n").strip()
    if not parsed.text:
        raise EmptyText(
            "No text could be extracted. Scanned PDFs contain images, not text; "
            "upload a text-based PDF, DOCX, MD, or TXT instead."
        )
    return parsed
