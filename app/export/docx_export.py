"""Markdown-ish text -> DOCX (headings, bullets, paragraphs)."""

from __future__ import annotations

import io
import re

import docx


def _flush(d, para_lines: list[str]) -> None:
    if para_lines:
        d.add_paragraph("\n".join(para_lines))
        para_lines.clear()


def to_docx(text: str, title: str | None = None) -> bytes:
    d = docx.Document()
    if title:
        d.core_properties.title = title
    for block in re.split(r"\n\s*\n", text.strip()):
        para_lines: list[str] = []
        for line in block.splitlines():
            m = re.match(r"^(#{1,4})\s+(.*)$", line)
            if m:
                _flush(d, para_lines)
                d.add_heading(m.group(2).strip(), level=min(len(m.group(1)), 4))
            elif re.match(r"^\s*[-*]\s+", line):
                _flush(d, para_lines)
                d.add_paragraph(re.sub(r"^\s*[-*]\s+", "", line), style="List Bullet")
            else:
                para_lines.append(line)
        _flush(d, para_lines)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
