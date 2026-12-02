import io

import docx
import pytest

from app.kb.chunking import MAX_CHARS, OVERLAP, chunk_text
from app.kb.parsing import (
    EmptyText,
    UnsupportedFile,
    parse_file,
    sanitize_filename,
    split_front_matter,
)


def test_heading_preservation_and_ids():
    text = (
        "# Work\n\n## Role A, Company X\n"
        + "- did a thing that matters a lot.\n" * 8
        + "\n## Role B, Company Y\n"
        + "- other work item with detail.\n" * 8
    )
    chunks = chunk_text(text)
    assert [c.ord for c in chunks] == list(range(len(chunks)))
    assert chunks[0].heading == "Work > Role A, Company X"
    assert chunks[-1].heading == "Work > Role B, Company Y"
    assert chunk_text(text) == chunks  # stable


def test_size_and_overlap_bounds():
    para = " ".join(f"Sentence number {i} describes some work." for i in range(120))
    chunks = chunk_text("# Big\n\n" + para)
    assert len(chunks) > 1
    assert all(len(c.text) <= MAX_CHARS for c in chunks)
    a, b = chunks[0].text, chunks[1].text
    assert b[:30] in a[-(OVERLAP + 60) :]


def test_small_sections_merge_forward():
    chunks = chunk_text("# Title\n\nShort.\n\n## Details\n" + "Long detail text here. " * 20)
    assert len(chunks) == 1
    assert chunks[0].heading == "Title > Details"
    assert "Short." in chunks[0].text


def test_front_matter():
    p = split_front_matter('---\ntitle: "My CV"\ndoc_type: cv\n---\n# Hello\nBody')
    assert p.title == "My CV" and p.doc_type == "cv"
    assert p.text.startswith("# Hello")


def test_parse_errors():
    with pytest.raises(UnsupportedFile):
        parse_file("virus.exe", b"MZ")
    with pytest.raises(EmptyText):
        parse_file("empty.txt", b"   \n ")


def test_parse_docx_headings():
    d = docx.Document()
    d.add_heading("Projects", level=1)
    d.add_paragraph("Built a thing with FastAPI.")
    buf = io.BytesIO()
    d.save(buf)
    parsed = parse_file("cv.docx", buf.getvalue())
    assert parsed.text.startswith("# Projects")
    assert "FastAPI" in parsed.text


def test_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my cv<script>.md") == "my cv_script_.md"
