"""Markdown-aware chunking.

Decision: each heading section becomes its own chunk so evidence stays
attributable to one role/project. Sections shorter than MIN_CHARS are merged
into the following section; sections longer than MAX_CHARS are split into
~TARGET_CHARS windows with OVERLAP characters of overlap.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CHARS = 900
TARGET_CHARS = 800
OVERLAP = 100
MIN_CHARS = 120
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass
class ChunkData:
    ord: int
    heading: str | None
    text: str


def _sections(text: str) -> list[tuple[str | None, str]]:
    """Split into (heading_path, body_with_heading_line) sections."""
    path: list[tuple[int, str]] = []
    sections: list[tuple[str | None, list[str]]] = []
    cur_heading: str | None = None
    cur: list[str] = []
    for line in text.splitlines():
        m = _HEADING_RE.match(line)
        if m:
            if any(s.strip() for s in cur):
                sections.append((cur_heading, cur))
            level, title = len(m.group(1)), m.group(2).strip()
            path = [p for p in path if p[0] < level] + [(level, title)]
            cur_heading = " > ".join(t for _, t in path)
            cur = [line]
        else:
            cur.append(line)
    if any(s.strip() for s in cur):
        sections.append((cur_heading, cur))
    return [(h, "\n".join(lines).strip()) for h, lines in sections]


def _window(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    out: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + TARGET_CHARS)
        if end < len(text):
            cut = max(
                text.rfind("\n", start + TARGET_CHARS // 2, end),
                text.rfind(". ", start + TARGET_CHARS // 2, end),
            )
            if cut > start:
                end = cut + 1
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return [o for o in out if o]


def chunk_text(text: str) -> list[ChunkData]:
    merged: list[tuple[str | None, str]] = []
    pending: tuple[str | None, str] | None = None
    for heading, body in _sections(text):
        if pending is not None:
            heading = heading or pending[0]
            body = pending[1] + "\n\n" + body
            pending = None
        if len(body) < MIN_CHARS:
            pending = (heading, body)
            continue
        merged.append((heading, body))
    if pending is not None:
        if merged:
            h, b = merged[-1]
            merged[-1] = (h, b + "\n\n" + pending[1])
        else:
            merged.append(pending)
    chunks: list[ChunkData] = []
    for heading, body in merged:
        for piece in _window(body):
            chunks.append(ChunkData(ord=len(chunks), heading=heading, text=piece))
    return chunks
