"""Safe Markdown -> HTML rendering (markdown-it with HTML disabled, then nh3)."""

from __future__ import annotations

import re

import nh3
from markdown_it import MarkdownIt

_md = MarkdownIt("commonmark", {"html": False, "linkify": False})
_ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "code",
    "pre",
    "blockquote",
    "span",
}
_ALLOWED_ATTRS = {"span": {"class", "data-eid"}}
_CITE_RE = re.compile(r"\[(E\d+|GAP)\]")


def to_html(markdown_text: str, cited: bool = False) -> str:
    """Render Markdown to sanitized HTML; in cited mode, [E#] tags become chips."""
    html = _md.render(markdown_text or "")
    if cited:
        html = _CITE_RE.sub(
            lambda m: f'<span class="cite" data-eid="{m.group(1)}">{m.group(1)}</span>', html
        )
    return nh3.clean(html, tags=_ALLOWED_TAGS, attributes=_ALLOWED_ATTRS, link_rel=None)
