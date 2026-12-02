"""Markdown-ish text -> PDF with reportlab."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def to_pdf(text: str, title: str | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=title or "CareerForge",
    )
    styles = getSampleStyleSheet()
    story = []
    for block in re.split(r"\n\s*\n", text.strip()):
        for line in block.splitlines():
            m = re.match(r"^(#{1,4})\s+(.*)$", line)
            if m:
                story.append(
                    Paragraph(
                        escape(m.group(2)),
                        styles["Heading2" if len(m.group(1)) <= 2 else "Heading3"],
                    )
                )
            elif re.match(r"^\s*[-*]\s+", line):
                story.append(
                    Paragraph(
                        "&bull; " + escape(re.sub(r"^\s*[-*]\s+", "", line)), styles["BodyText"]
                    )
                )
            else:
                story.append(Paragraph(escape(line), styles["BodyText"]))
        story.append(Spacer(1, 8))
    doc.build(story)
    return buf.getvalue()
